#!/usr/bin/env python3
"""
repo-gcx - AOSP 部分源码下载工具

这是一个轻量级的类 repo 工具，用于下载和管理 AOSP (Android Open Source Project)
的部分源码仓库。

功能特性:
- 基于 manifest.xml 配置文件管理多个 Git 仓库
- 支持通过 -m 参数指定不同的 manifest 文件
- 支持通过 -b 参数指定分支名称（可选）
- 自动记住上次使用的 manifest，无需重复指定
- 如果不指定分支，默认使用 manifest 中定义的 revision
- 支持统一的分支/版本管理
- 支持初始化、同步、切换分支等操作

使用方法:
  python repo-gcx.py init -m <manifest名称> [-b <分支名>]   # 初始化下载源码
  python repo-gcx.py sync                                   # 同步所有仓库
  python repo-gcx.py switch -m <manifest名称> -b <分支名>   # 切换到其他分支
  python repo-gcx.py checkout <仓库路径> <引用>             # 单独检出某个仓库
  python repo-gcx.py status                                 # 查看当前状态
  python repo-gcx.py list                                   # 列出可用manifest

示例:
  # 使用 manifest 中的默认分支
  python repo-gcx.py init -m android-11-bluetooth

  # 指定特定分支
  python repo-gcx.py init -m android-11-bluetooth -b android-11.0.0_r48

  # 同步所有仓库
  python repo-gcx.py sync

  # 切换到其他分支
  python repo-gcx.py switch -m android-11-bluetooth -b android-12.0.0_r1

  # 单独检出某个仓库
  python repo-gcx.py checkout packages/apps/Bluetooth android-11.0.0_r45

  # 查看当前状态
  python repo-gcx.py status
"""

import os
import sys
import io
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET
import getopt

# Windows 编码兼容
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')


# ===============================
# 路径配置区域
# ===============================

# 获取当前脚本所在的目录（即 repo-gcx/ 目录）
SCRIPT_DIR = Path(__file__).resolve().parent

# AOSP 源码根目录（repo-gcx 的父目录，所有源码将下载到这里）
AOSP_ROOT = SCRIPT_DIR.parent

# manifest XML 配置文件存放目录（位于 repo-gcx/xml/）
XML_DIR = SCRIPT_DIR / "xml"

# 状态文件，用于保存当前正在使用的 manifest 名称
STATE_FILE = SCRIPT_DIR / ".current_manifest"


# ===============================
# 基础工具函数
# ===============================

def run_command(command, working_directory=None):
    """
    执行 Git 命令并打印执行信息

    参数:
        command: 命令列表，如 ["git", "clone", "url"]
        working_directory: 执行命令的工作目录（可选）

    异常:
        如果命令执行失败（返回非零退出码），会抛出 CalledProcessError
    """
    print(f"[EXEC] {' '.join(command)}")
    try:
        result = subprocess.run(
            command,
            cwd=working_directory,
            check=True,  # 如果命令失败，自动抛出异常
            capture_output=False
        )
        return result
    except subprocess.CalledProcessError as error:
        print(f"[ERROR] 命令执行失败: {' '.join(command)}")
        print(f"错误代码: {error.returncode}")
        raise


def save_current_manifest(manifest_name):
    """
    将当前使用的 manifest 名称保存到状态文件

    这样下次运行命令时就不需要再用 -m 参数指定 manifest

    参数:
        manifest_name: manifest 文件名（不含 .xml 扩展名）
    """
    manifest_file = XML_DIR / f"{manifest_name}.xml"

    # 在保存之前，先验证 manifest 文件是否真的存在
    if not manifest_file.exists():
        print(f"[ERROR] Manifest 文件不存在: {manifest_file}")
        list_available_manifests()
        sys.exit(1)

    STATE_FILE.write_text(manifest_name.strip())
    print(f"[OK] 已保存当前 manifest: {manifest_name}")


def load_saved_manifest():
    """
    从状态文件中读取上次保存的 manifest 名称

    返回:
        str: manifest 名称，如果不存在则返回 None
    """
    if not STATE_FILE.exists():
        return None

    saved_name = STATE_FILE.read_text().strip()

    # 如果状态文件为空，返回 None
    if not saved_name:
        return None

    # 验证保存的 manifest 文件是否仍然存在
    manifest_file = XML_DIR / f"{saved_name}.xml"
    if not manifest_file.exists():
        print(f"[WARN] 之前保存的 manifest '{saved_name}' 已不存在")
        STATE_FILE.unlink()  # 删除无效的状态文件
        return None

    return saved_name


def resolve_manifest(cli_provided_manifest):
    """
    确定最终要使用的 manifest 名称

    优先级顺序:
    1. 命令行通过 -m 参数指定的 manifest（最高优先级）
    2. 状态文件中保存的上次使用的 manifest
    3. 如果都没有，则提示用户指定

    参数:
        cli_provided_manifest: 命令行提供的 manifest 名称（可能为 None）

    返回:
        str: 确定的 manifest 名称
    """
    # 如果命令行指定了 manifest，直接使用
    if cli_provided_manifest:
        # 验证指定的 manifest 是否存在
        manifest_file = XML_DIR / f"{cli_provided_manifest}.xml"
        if not manifest_file.exists():
            print(f"[ERROR] 找不到指定的 manifest: {manifest_file}")
            list_available_manifests()
            sys.exit(1)
        return cli_provided_manifest

    # 否则尝试使用上次保存的 manifest
    saved = load_saved_manifest()
    if saved:
        print(f"[INFO] 使用上次保存的 manifest: {saved}")
        return saved

    # 如果都没有，提示用户指定
    print("[ERROR] 未指定 manifest，请使用 -m 参数指定")
    list_available_manifests()
    sys.exit(1)


def list_available_manifests():
    """
    列出 xml 目录下所有可用的 manifest 文件
    """
    if not XML_DIR.exists():
        print(f"[WARN] XML 目录不存在: {XML_DIR}")
        return

    manifest_files = sorted(XML_DIR.glob("*.xml"))

    if manifest_files:
        print("\n可用的 manifests:")
        for manifest_file in manifest_files:
            print(f"  - {manifest_file.stem}")
        print()
    else:
        print(f"[WARN] 在 {XML_DIR} 目录下没有找到任何 .xml 文件\n")


def parse_manifest_xml(manifest_name, override_revision=None):
    """
    解析 manifest XML 文件，提取所有项目配置信息

    参数:
        manifest_name: manifest 名称（不含 .xml）
        override_revision: 覆盖的分支/版本名称（命令行参数，优先级最高）
                          如果为 None，则使用 manifest 中定义的 revision

    返回:
        list: 项目配置字典列表，每个字典包含:
            - name: 远程仓库名称
            - path: 本地存放路径
            - revision: 分支/版本标签
            - fetch: 远程仓库 URL

    版本优先级:
        1. override_revision（命令行 -b 参数）
        2. project 标签自身的 revision 属性
        3. default 标签的 revision 属性（默认值）
    """
    xml_file_path = XML_DIR / f"{manifest_name}.xml"

    # 检查文件是否存在
    if not xml_file_path.exists():
        print(f"[ERROR] Manifest 文件不存在: {xml_file_path}")
        sys.exit(1)

    # 解析 XML 文件
    try:
        xml_tree = ET.parse(xml_file_path)
        root_element = xml_tree.getroot()
    except ET.ParseError as parse_error:
        print(f"[ERROR] XML 解析失败: {xml_file_path}")
        print(f"错误详情: {parse_error}")
        sys.exit(1)

    # 提取 <default> 标签中的默认 revision
    default_element = root_element.find("default")
    default_revision = None
    if default_element is not None:
        default_revision = default_element.get("revision")

    # 提取 <remote> 标签中的远程仓库地址
    remote_element = root_element.find("remote")
    if remote_element is None:
        print(f"[ERROR] Manifest 中缺少 <remote> 标签: {xml_file_path}")
        sys.exit(1)

    remote_fetch_base = remote_element.get("fetch")
    if not remote_fetch_base:
        print(f"[ERROR] <remote> 标签缺少 'fetch' 属性: {xml_file_path}")
        sys.exit(1)

    # 去除末尾的斜杠，避免 URL 拼接问题
    remote_fetch_base = remote_fetch_base.rstrip('/')

    # 解析所有 <project> 标签
    projects_list = []
    project_elements = root_element.findall("project")

    for project_elem in project_elements:
        project_name = project_elem.get("name")
        project_path = project_elem.get("path")

        # 检查必要属性是否存在
        if not project_name or not project_path:
            print(f"[WARN] 跳过无效的项目配置（缺少 name 或 path 属性）")
            continue

        # 确定该项目使用的 revision（按优先级）
        # 如果没有 override_revision，就使用 manifest 中定义的值
        revision = (
            override_revision           # 1. 命令行 -b 参数（最高优先级）
            or project_elem.get("revision")  # 2. project 自身的 revision
            or default_revision         # 3. default 的 revision（默认）
        )

        # 如果仍然没有 revision，报错
        if revision is None:
            print(f"[ERROR] 项目 '{project_name}' 没有定义 revision")
            print(f"   请在 <project> 或 <default> 标签中指定 revision 属性")
            sys.exit(1)

        # 拼接完整的远程仓库 URL
        # 例如: https://aosp.tuna.tsinghua.edu.cn/platform/frameworks/base
        full_remote_url = f"{remote_fetch_base}/{project_name}"

        # 添加到项目列表
        projects_list.append({
            "name": project_name,
            "path": project_path,
            "revision": revision,
            "fetch": full_remote_url,
        })

    return projects_list


# ===============================
# 核心命令实现
# ===============================

def cmd_init(manifest_name, branch_override=None):
    """
    初始化命令：克隆所有配置的仓库到本地

    用法:
        repo-gcx init -m <manifest>              # 使用 manifest 中的默认分支
        repo-gcx init -m <manifest> -b <branch>  # 指定分支

    参数:
        manifest_name: manifest 名称
        branch_override: 覆盖的分支名称（可选）。如果为 None，使用 manifest 中定义的 revision
    """
    # 保存当前 manifest
    save_current_manifest(manifest_name)

    # 解析 manifest 获取所有项目配置
    # 如果 branch_override 为 None，会使用 manifest 中的默认 revision
    projects = parse_manifest_xml(manifest_name, branch_override)

    if not projects:
        print("[WARN] No projects configured in manifest")
        sys.exit(1)

    # 显示目标分支信息
    target_branch = branch_override if branch_override else projects[0]["revision"]
    if branch_override:
        print(f"\n[START] Initializing {len(projects)} repositories")
        print(f"Target branch: {target_branch} (specified by -b)\n")
    else:
        print(f"\n[START] Initializing {len(projects)} repositories")
        print(f"Target branch: {target_branch} (using manifest default)\n")

    success_count = 0
    fail_count = 0

    # 逐个初始化项目
    for project_config in projects:
        try:
            initialize_single_project(project_config)
            success_count += 1
        except Exception as error:
            print(f"[ERROR] Init failed [{project_config['path']}]: {error}")
            fail_count += 1

    # 输出统计信息
    print(f"\n{'='*60}")
    print(f"[DONE] Initialization completed!")
    print(f"   Success: {success_count}")
    print(f"   Failed:  {fail_count}")
    print(f"{'='*60}\n")

    if fail_count > 0:
        sys.exit(1)


def initialize_single_project(project_config):
    """
    初始化单个 Git 仓库

    逻辑:
    - 如果目录已存在：fetch 最新代码并切换到指定引用（分支或标签）
    - 如果目录不存在：克隆新仓库

    参数:
        project_config: 项目配置字典，包含 name, path, revision, fetch
    """
    local_path = AOSP_ROOT / project_config["path"]
    remote_url = project_config["fetch"]
    target_revision = project_config["revision"]

    if local_path.exists():
        # 情况1: 目录已存在，执行 fetch + checkout
        print(f"\n==> [{project_config['path']}] 切换到 {target_revision}")

        # 先 fetch 获取最新的远程引用（包括 tags）
        run_command(["git", "fetch", "origin", "--tags"], working_directory=local_path)

        # 尝试判断是分支还是标签
        # 先检查是否是标签
        try:
            # 尝试直接 checkout（适用于分支和标签）
            run_command(
                ["git", "checkout", target_revision],
                working_directory=local_path
            )
        except subprocess.CalledProcessError:
            # 如果失败，尝试从 origin 创建分支
            print(f"[INFO] '{target_revision}' 不是本地引用，尝试从远程获取...")
            run_command(
                ["git", "checkout", "-B", target_revision, f"origin/{target_revision}"],
                working_directory=local_path
            )
    else:
        # 情况2: 目录不存在，执行 clone
        print(f"\n==> [{project_config['path']}] 克隆 {target_revision}")

        # 确保父目录存在（非常重要！）
        local_path.parent.mkdir(parents=True, exist_ok=True)

        # 克隆仓库（使用 --depth 1 进行浅克隆，加快速度）
        # 对于标签，需要使用完整深度或者 --depth 配合 --branch
        run_command([
            "git", "clone",
            "--depth", "1",  # 只克隆最近一次提交，大幅减少下载量
            "--branch", target_revision,  # --branch 可以接受分支名或标签名
            remote_url,
            str(local_path)
        ])


def cmd_sync(manifest_name):
    """
    同步命令：更新所有仓库到最新版本

    用法: repo-gcx sync

    对每个已存在的仓库执行 git pull 操作

    参数:
        manifest_name: manifest 名称
    """
    projects = parse_manifest_xml(manifest_name)

    if not projects:
        print("[WARN] No projects configured in manifest")
        sys.exit(1)

    print(f"\n[START] Syncing {len(projects)} repositories\n")

    success_count = 0
    fail_count = 0
    skip_count = 0

    for project_config in projects:
        local_path = AOSP_ROOT / project_config["path"]

        if local_path.exists():
            try:
                print(f"\n==> [{project_config['path']}] Fetching latest code")

                # 先 fetch 获取远程更新
                run_command(["git", "fetch", "origin", "--tags"], working_directory=local_path)

                # 获取当前 HEAD 所在的引用类型
                result = subprocess.run(
                    ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                    cwd=local_path,
                    capture_output=True,
                    text=True,
                    check=True
                )
                current_branch = result.stdout.strip()

                # 如果是分离 HEAD 状态（detached HEAD），说明在标签上
                if current_branch == "HEAD":
                    # 获取当前检出的标签名
                    result = subprocess.run(
                        ["git", "describe", "--tags", "--exact-match"],
                        cwd=local_path,
                        capture_output=True,
                        text=True
                    )
                    if result.returncode == 0:
                        tag_name = result.stdout.strip()
                        print(f"[INFO] Currently on tag: {tag_name}")
                        print(f"[INFO] Tag is a fixed reference, no merge needed")
                    else:
                        print(f"[INFO] Currently in detached HEAD state")
                else:
                    # 在分支上，执行 merge
                    print(f"[INFO] Currently on branch: {current_branch}")
                    run_command(
                        ["git", "merge", f"origin/{current_branch}"],
                        working_directory=local_path
                    )

                success_count += 1
            except Exception as error:
                print(f"[ERROR] Sync failed [{project_config['path']}]: {error}")
                fail_count += 1
        else:
            print(f"[WARN] Skip [{project_config['path']}]: directory not found")
            skip_count += 1

    # 输出统计信息
    print(f"\n{'='*60}")
    print(f"[DONE] Sync completed!")
    print(f"   Success: {success_count}")
    print(f"   Failed:  {fail_count}")
    print(f"   Skipped: {skip_count}")
    print(f"{'='*60}\n")

    if fail_count > 0:
        sys.exit(1)


def cmd_switch(manifest_name, new_branch):
    """
    切换分支命令：将所有仓库切换到指定分支或标签

    用法: repo-gcx switch -m <manifest> -b <新分支名或标签>

    参数:
        manifest_name: manifest 名称
        new_branch: 要切换到的新分支名或标签
    """
    if not new_branch:
        print("[ERROR] Usage: switch -m <manifest> -b <branch_or_tag>")
        print("Example: repo-gcx switch -m android-11-bluetooth -b android-12.0.0_r1")
        sys.exit(1)

    projects = parse_manifest_xml(manifest_name, new_branch)

    print(f"\n[START] Switching {len(projects)} repositories to: {new_branch}\n")

    success_count = 0
    fail_count = 0
    skip_count = 0

    for project_config in projects:
        local_path = AOSP_ROOT / project_config["path"]

        if local_path.exists():
            try:
                print(f"\n==> [{project_config['path']}] Switching to {new_branch}")

                # Fetch 远程更新和标签
                run_command(["git", "fetch", "origin", "--tags"], working_directory=local_path)

                # 尝试直接 checkout（适用于分支和标签）
                try:
                    run_command(
                        ["git", "checkout", new_branch],
                        working_directory=local_path
                    )
                except subprocess.CalledProcessError:
                    # 如果失败，尝试从 origin 创建分支
                    print(f"[INFO] '{new_branch}' is not a local reference, trying remote...")
                    run_command(
                        ["git", "checkout", "-B", new_branch, f"origin/{new_branch}"],
                        working_directory=local_path
                    )

                success_count += 1
            except Exception as error:
                print(f"[ERROR] Switch failed [{project_config['path']}]: {error}")
                fail_count += 1
        else:
            print(f"[WARN] Skip [{project_config['path']}]: directory not found")
            skip_count += 1

    # 输出统计信息
    print(f"\n{'='*60}")
    print(f"[DONE] Switch completed!")
    print(f"   Success: {success_count}")
    print(f"   Failed:  {fail_count}")
    print(f"   Skipped: {skip_count}")
    print(f"{'='*60}\n")

    if fail_count > 0:
        sys.exit(1)
def cmd_diff(args, manifest_name):
    """显示所有仓库或指定仓库的修改"""
    projects = parse_manifest_xml(manifest_name)

    if not projects:
        print("[WARN] No projects configured in manifest")
        sys.exit(1)

    if len(args) >= 1:
        target_path = args[0]
        local_path = AOSP_ROOT / target_path

        if not local_path.exists():
            print(f"[ERROR] Repository does not exist: {local_path}")
            sys.exit(1)

        print(f"\n{'='*70}")
        print(f"Diff for: {target_path}")
        print(f"{'='*70}\n")

        try:
            subprocess.run(["git", "diff"], cwd=local_path, check=True)

            result = subprocess.run(
                ["git", "diff", "--staged"],
                cwd=local_path,
                capture_output=True,
                text=True
            )

            if result.stdout.strip():
                print(f"\n{'='*70}")
                print("Staged changes:")
                print(f"{'='*70}\n")
                print(result.stdout)
        except subprocess.CalledProcessError as error:
            print(f"[ERROR] Diff failed: {error}")
            sys.exit(1)
    else:
        print(f"\n{'='*70}")
        print("Repository Changes Summary")
        print(f"{'='*70}\n")

        modified_count = 0
        clean_count = 0
        missing_count = 0

        for project_config in projects:
            local_path = AOSP_ROOT / project_config["path"]

            if not local_path.exists():
                print(f"[MISSING] {project_config['path']}")
                missing_count += 1
                continue

            try:
                result = subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=local_path,
                    capture_output=True,
                    text=True,
                    check=True
                )

                changes = result.stdout.strip()

                if changes:
                    modified_count += 1
                    changed_files = len(changes.split('\n'))

                    result = subprocess.run(
                        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                        cwd=local_path,
                        capture_output=True,
                        text=True,
                        check=True
                    )
                    current_branch = result.stdout.strip()

                    print(f"[MODIFIED] {project_config['path']}")
                    print(f"           Branch: {current_branch}, Changed files: {changed_files}")

                    for line in changes.split('\n')[:5]:
                        print(f"             {line}")

                    if changed_files > 5:
                        print(f"             ... and {changed_files - 5} more files")
                    print()
                else:
                    clean_count += 1
            except Exception as error:
                print(f"[ERROR] {project_config['path']}: {error}")

        print(f"\n{'='*70}")
        print(f"Summary:")
        print(f"  Modified: {modified_count}")
        print(f"  Clean:    {clean_count}")
        print(f"  Missing:  {missing_count}")
        print(f"  Total:    {len(projects)}")
        print(f"{'='*70}\n")


def cmd_log(args, manifest_name):
    """显示所有仓库或指定仓库的提交历史"""
    projects = parse_manifest_xml(manifest_name)

    if not projects:
        print("[WARN] No projects configured in manifest")
        sys.exit(1)

    target_path = None
    commit_count = 5

    if len(args) >= 1:
        target_path = args[0]
        if len(args) >= 3 and args[1] == "-n":
            try:
                commit_count = int(args[2])
            except ValueError:
                print(f"[ERROR] Invalid commit count: {args[2]}")
                sys.exit(1)

    if target_path:
        local_path = AOSP_ROOT / target_path

        if not local_path.exists():
            print(f"[ERROR] Repository does not exist: {local_path}")
            sys.exit(1)

        print(f"\n{'='*70}")
        print(f"Commit Log: {target_path}")
        print(f"{'='*70}\n")

        try:
            subprocess.run(
                ["git", "log", f"-{commit_count}", "--oneline"],
                cwd=local_path,
                check=True
            )
        except subprocess.CalledProcessError as error:
            print(f"[ERROR] Log failed: {error}")
            sys.exit(1)
    else:
        print(f"\n{'='*70}")
        print("Latest Commits Summary")
        print(f"{'='*70}\n")

        for project_config in projects:
            local_path = AOSP_ROOT / project_config["path"]

            if not local_path.exists():
                print(f"[MISSING] {project_config['path']}")
                continue

            try:
                result = subprocess.run(
                    ["git", "log", "-1", "--oneline"],
                    cwd=local_path,
                    capture_output=True,
                    text=True,
                    check=True
                )

                ref_result = subprocess.run(
                    ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                    cwd=local_path,
                    capture_output=True,
                    text=True,
                    check=True
                )
                current_ref = ref_result.stdout.strip()

                print(f"[{project_config['path']}]")
                print(f"  Branch: {current_ref}")
                print(f"  Latest: {result.stdout.strip()}")
                print()
            except Exception as error:
                print(f"[ERROR] {project_config['path']}: {error}")

        print(f"{'='*70}\n")


def cmd_status(manifest_name):
    """
    状态命令：显示当前 manifest 和所有仓库的状态

    用法: repo-gcx status

    参数:
        manifest_name: manifest 名称
    """
    print("=" * 70)
    print("AOSP Repository Status")
    print("=" * 70)

    # 显示当前使用的 manifest
    saved_manifest = load_saved_manifest()
    if saved_manifest:
        print(f"Current manifest: {saved_manifest}")
    else:
        print("Current manifest: (not set)")

    print(f"Manifest directory: {XML_DIR}")
    print(f"AOSP root directory: {AOSP_ROOT}")
    print("=" * 70)

    # 解析并显示所有项目
    projects = parse_manifest_xml(manifest_name)

    if not projects:
        print("\n[WARN] No projects configured in manifest\n")
        return

    print(f"\nProjects ({len(projects)} total):\n")

    for project_config in projects:
        local_path = AOSP_ROOT / project_config["path"]
        exists_mark = "[OK]" if local_path.exists() else "[MISSING]"

        # 格式化输出，对齐更美观
        path_str = project_config["path"]
        revision_str = project_config["revision"]
        print(f"{exists_mark} {path_str:45s} -> {revision_str}")

    print("\n" + "=" * 70)


def show_usage():
    """
    显示帮助信息和使用说明
    """
    help_text = """
=====================================================================
       repo-gcx - AOSP Partial Source Download Tool
=====================================================================

  Usage:
    repo-gcx init -m <manifest> [-b <branch>]   Initialize repos
    repo-gcx sync                               Sync all repos
    repo-gcx switch -m <manifest> -b <branch>   Switch branch/tag
    repo-gcx checkout <path> <ref>              Checkout specific repo
    repo-gcx diff [path]                        Show changes
    repo-gcx log [path] [-n <count>]            Show commit logs
    repo-gcx status                             Show current status
    repo-gcx list                               List available manifests

  Parameters:
    -m <manifest>  Specify manifest name (without .xml extension)
    -b <branch>    Specify branch or tag name (optional)

  Examples:
    # Use default branch/tag from manifest
    repo-gcx init -m android-11-bluetooth

    # Specify a specific branch or tag
    repo-gcx init -m android-11-bluetooth -b android-11.0.0_r48

    # Sync all repositories
    repo-gcx sync

    # Switch to another branch or tag
    repo-gcx switch -m android-11-bluetooth -b android-12.0.0_r1

    # Checkout a specific repository
    repo-gcx checkout packages/apps/Bluetooth android-11.0.0_r45

    # Show changes in all repositories
    repo-gcx diff

    # Show detailed diff for a specific repository
    repo-gcx diff frameworks/base

    # Show latest commits for all repositories
    repo-gcx log

    # Show detailed log for a specific repository
    repo-gcx log frameworks/base -n 10

    # Show current status
    repo-gcx status

    # List available manifests
    repo-gcx list

=====================================================================
    """
    print(help_text)
    sys.exit(0)


def main():
    """
    主函数：解析命令行参数并分发到对应的命令处理函数

    命令行格式:
        repo-gcx <command> [-m manifest] [-b branch] [args...]

    支持的命令:
        - init: 初始化下载源码（-b 可选）
        - sync: 同步所有仓库
        - switch: 切换分支（需要 -b）
        - checkout: 单独检出仓库
        - diff: 显示修改
        - log: 显示提交日志
        - status: 显示状态
        - list: 列出可用 manifests
    """
    # 如果没有提供任何参数，显示帮助信息
    if len(sys.argv) == 1:
        show_usage()

    # 第一个参数应该是命令名称
    command_name = sys.argv[1]

    # 特殊命令：list（不需要解析其他参数）
    if command_name == "list":
        list_available_manifests()
        sys.exit(0)

    # 解析剩余的命令行选项
    remaining_args = sys.argv[2:]

    try:
        opts, args = getopt.getopt(remaining_args, "m:b:h")
    except getopt.GetoptError as error:
        print(f"[ERROR] Invalid option: {error}")
        show_usage()

    # 提取 -m 和 -b 参数的值
    manifest_param = None
    branch_param = None

    for option, value in opts:
        if option == "-m":
            manifest_param = value
        elif option == "-b":
            branch_param = value
        elif option == "-h":
            show_usage()

    # 对于 init 和 switch 命令，-m 是必需的（但可以通过状态文件省略）
    # 对于 sync、status、diff、log 命令，如果没有 -m，使用状态文件中保存的 manifest
    if command_name in ["init", "switch", "sync", "status", "diff", "log"]:
        active_manifest = resolve_manifest(manifest_param)
    else:
        # checkout 等其他命令可能不需要 manifest
        active_manifest = manifest_param

    # 根据命令名称分发到对应的处理函数
    if command_name == "init":
        # init 命令：branch_param 是可选的
        # 如果不指定 -b，会使用 manifest 中的默认 revision
        cmd_init(active_manifest, branch_param)

    elif command_name == "sync":
        cmd_sync(active_manifest)

    elif command_name == "switch":
        # switch 命令：branch_param 是必需的
        if not branch_param:
            print("[ERROR] switch command requires -b parameter")
            print("Usage: repo-gcx switch -m <manifest> -b <branch>")
            sys.exit(1)
        cmd_switch(active_manifest, branch_param)

    elif command_name == "checkout":
        cmd_checkout(args, active_manifest)

    elif command_name == "diff":
        cmd_diff(args, active_manifest)

    elif command_name == "log":
        cmd_log(args, active_manifest)

    elif command_name == "status":
        cmd_status(active_manifest)

    else:
        print(f"[ERROR] Unknown command: {command_name}")
        show_usage()


if __name__ == "__main__":
    main()

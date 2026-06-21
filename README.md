# repo-gcx

一个轻量级的 AOSP 部分源码下载和管理工具。

## 简介

repo-gcx 是一个类似 Google repo 的工具，但更加轻量和易用。它允许你只下载 AOSP 中你需要的部分源码仓库，而不是整个 Android 源码树（数百 GB）。

**主要特点：**
- 🎯 按需下载指定的源码仓库
- 📝 基于 XML manifest 配置管理多个仓库
- 🔄 完美支持 AOSP 的分支和标签切换
- 💾 自动记忆上次使用的配置
- 🔍 提供 diff、log、status 等实用命令
- 🌍 跨平台支持（Windows/Linux/macOS）

## 安装

### 1. 克隆工具
```bash
cd ~/my-aosp 
git clone https://github.com/yourname/repo-gcx.git
```
### 2. 设置全局命令（可选）
```bash
cp repo-gcx/repo-gcx ~/bin/repo-gcx 
chmod +x ~/bin/repo-gcx

echo 'export PATH="$HOME/bin:$PATH"' >> ~/.bashrc 
source ~/.bashrc
```
## 快速开始

### 1. 创建 Manifest 配置

在 `repo-gcx/xml/` 目录下创建 XML 配置文件：
```xml
<?xml version="1.0" encoding="UTF-8"?>
<manifest>
    <remote name="aosp" fetch="https://aosp.tuna.tsinghua.edu.cn/platform"/> 
    <default revision="android-11.0.0_r48"/>
    <project path="frameworks/base" name="frameworks/base"/>
    <project path="packages/apps/Bluetooth" name="packages/apps/Bluetooth"/>
    <project path="system/bt" name="system/bt"/>
</manifest>
```

保存为 `repo-gcx/xml/android-11-bluetooth.xml`

### 2. 初始化下载
```bash
cd ~/my-aosp 
repo-gcx init -m android-11-bluetooth
```
### 3. 常用操作

```bash
repo-gcx sync
repo-gcx status
repo-gcx diff
```





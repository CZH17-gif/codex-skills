---
name: android-emulator-ubuntu
description: Use when asked to install, start, or troubleshoot Google's Android Emulator on Ubuntu, create an Android Virtual Device (AVD), or install and verify an Android APK in that emulator.
---

# Ubuntu 上的 Google Android Emulator

把模拟器、安卓系统镜像、虚拟设备和应用的完成状态分别验证。已有可用设备时优先复用。用户只要求下载时，交付校验通过的安装文件和官方链接。

## 官方入口

- [Android Studio 和 Linux 命令行工具下载](https://developer.android.com/studio)。图形安装走 Android Studio 的 Device Manager（设备管理器）。轻量安装使用 SDK（软件开发工具包）命令行工具。
- [创建安卓虚拟设备](https://developer.android.com/studio/run/managing-avds)、[SDK Manager](https://developer.android.com/tools/sdkmanager) 和 [启动模拟器](https://developer.android.com/studio/run/emulator-commandline)。
- [Linux 硬件加速](https://developer.android.com/studio/run/emulator-acceleration) 和 [ADB（安卓调试桥）](https://developer.android.com/tools/adb)。

## 安装并启动

1. 用 `/etc/os-release`、`uname -m` 和 `df -h` 确认 Ubuntu 版本、处理器架构和目标磁盘空间。检查已有 SDK 和虚拟设备。Linux 上用 `emulator -accel-check` 验证 KVM（内核提供的虚拟化加速）。若失败，按官方文档排查虚拟化支持和当前用户对 `/dev/kvm` 的权限。
2. 用 Device Manager 或 `sdkmanager` 安装 `emulator`、`platform-tools` 和与主机架构匹配的系统镜像。使用命令行前核实所选工具版本所需的 Java 环境。通过官方仓库确认包名、版本和校验值。大文件中断时优先续传，完成后核对完整文件的校验值，再解压或运行。
3. 用 Device Manager 或官方命令行工具创建 AVD（安卓虚拟设备）。已有的旧版 SDK 可使用随附的 `avdmanager`。如果程序已经解压但设备创建工具提示 emulator 包缺失，检查 SDK 根目录和包注册状态，通过 SDK Manager 补齐。启动后先确认目标设备在线，再确认安卓启动完成。

下面是在 Ubuntu x86_64 上选用安卓 14 的示例。前提是官方命令行工具已按 SDK 目录结构安装并完成所需许可。

```bash
sdk="$HOME/Android/Sdk"
tools="$sdk/cmdline-tools/latest/bin"
image='system-images;android-34;google_apis_playstore;x86_64'
avd='Android_14'

"$tools/sdkmanager" --sdk_root="$sdk" emulator platform-tools "$image"
ANDROID_HOME="$sdk" "$tools/avdmanager" create avd --name "$avd" --package "$image"
"$sdk/emulator/emulator" -avd "$avd"
```

## 应用安装与验收

- 用 SDK 同目录的 `platform-tools/adb devices -l` 识别目标模拟器。每次对设备执行命令时用 `adb -s "<模拟器序列号>"` 指定目标。确认 `getprop sys.boot_completed` 为 `1` 后再安装应用。
- APK（安卓安装包）使用应用官方发布渠道。飞书中国版从 [飞书官方下载页](https://www.feishu.cn/download) 取得。若 APK 只有 ARM 库而主机是 x86_64，安装前读取目标安卓的 `ro.product.cpu.abilist`，确认系统镜像实际支持所需指令集。
- 安装后确认包名和版本，启动应用并查看前台界面。需要登录时交付到欢迎或登录页，让用户在界面完成账号验证。用户要桌面入口时，走桌面入口再验证一次。
- 若地点搜索页出现白屏，检查宿主机内嵌 Google 地图的网络和脚本加载错误。连通恢复后重新打开面板并验证搜索。把虚拟位置功能测试放在没有正式业务账号的测试设备中。

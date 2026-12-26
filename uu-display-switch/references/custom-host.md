# 开源端原生双屏维护

本例为 Ubuntu X11 上的定制主机。公开 Skill 只含诊断方法和脚本。补丁、二进制和回退材料保留在目标主机。

## 切回失败的识别

旧主机在两个标签间复用同一条视频轨，视频包标记的来源固定为 0。在一次 Windows 会话中，切到第二屏收到了选屏请求，点回第一屏时没有观察到对应请求，标签变了而画面留在第二屏。单独改屏幕编号、镜像通知、重设分辨率均未稳定解决。客户端内部行为未作直接验证。

新版本从含手机输入补丁的基线构建。满足以下条件时，两个原生标签分别绑定稳定的视频轨。

- Windows 控制端直接建立桌面连接，X11 启用多显示器，恰好两块活动屏，客户端提供至少两条能接收视频的媒体通道。
- 主机为每块屏单独采集、编码，按实际来源填写视频包的采集编号。绝对鼠标事件按其屏幕编号、屏幕尺寸和 X11 原点定位。双路同时运行会增加编码和上传开销。
- 手机端实测绝对指针事件可能省略屏幕编号，手机保持原有单路选屏，按所选屏同步画面和输入坐标。其他未满足条件的连接也沿用单轨路径。出现单标签先核对入口和版本，再查桌面连接与活动输出。仅有终端或工具连接时，退出自己开的测试终端后单独进入桌面。不要断开他人的连接。
- [只读检查](../scripts/check-custom-host.sh)接受日志起始范围，例如 `bash scripts/check-custom-host.sh '10 minutes ago'`。近期双轨启动次数和观察到的指针屏幕编号数量可跨会话，零值不能判故障。两次切屏间不一定发生重编码。验收以原生标签、两屏各自的实时标记、点击位置与重连为准。

## 手机输入

已解锁的 X11 桌面在粘贴通道就绪后，尝试将多字符提交整段粘贴。普通应用用 Ctrl+V，识别到终端时用 Ctrl+Shift+V。单字符、锁屏或通道不可用走原路径。不要假定所有剪贴板格式都能恢复，也不要因目标应用未确认而自动重发。

在空白测试框分别检验手机输入法剪贴板和手动输入。区分客户端分段、服务端处理、焦点和目标应用最终内容。只保留字符数、是否与样例逐字一致及事件计数。不能用服务端提供文本成功或模拟回放替代真机测试。

### 手机独占测试时的交接

已获准操作且远端使用 systemd 用户服务时，可在有有效图形环境变量的登录用户终端中从 Skill 目录执行下列命令。它只运行本次测试，输出为比较统计。保存单元名后退出本次 UU 终端，给手机交接桌面。仅在用户测完后回读。

```bash
name="uu-ime-check-$(date +%s)"
systemd-run --user --collect --unit="$name" --setenv=DISPLAY="$DISPLAY" \
  --setenv=XAUTHORITY="$XAUTHORITY" /usr/bin/python3 -u "$PWD/scripts/check-input.py"
printf '%s\n' "$name"
```

重新连接后，用刚才记录的单元名设置 `name`。只查看样例统计并关闭本次创建的测试框。

```bash
journalctl --user -u "$name.service" --no-pager -o cat |
  grep -E '^[12] (清空|[AB] 点中 [0-9]+|[AB] (完全一致|有差异|未输入|整段重复) +[0-9]+ / [0-9]+)$'
systemctl --user is-active --quiet "$name.service" && systemctl --user stop "$name.service"
```

## 本机重建

在登录用户的 `~/.local/state/uuremote/host-backups/native-*` 中找有 `accepted` 且与运行程序逐字节一致的唯一备份。旧 `display-*` 的单画布及按钮方案已经停用。不要默认选最新目录。先审核来源并校验 `candidate.sha256`、`before.sha256` 和 `sources.sha256`。缺失时停止替换。前两项分别对应当前候选程序与含输入补丁的旧原生程序，最后一项覆盖两个补丁和测试框。

本例基于 [uu-remote-linux 0.2.85](https://github.com/VallierDev/uu-remote-linux/tree/cea37f4b96895e60ee6c63b6df53dc2a78ddd6e5)。仅在有授权、合适的工具链和隔离干净的源代码目录时重建。令 `backup` 指向已核实的备份目录。其他版本先检查兼容性。

```bash
(
  set -eu
  test "$(git rev-parse HEAD)" = cea37f4b96895e60ee6c63b6df53dc2a78ddd6e5
  test -z "$(git status --porcelain)"
  for patch in mobile native; do
    git apply --check "${backup:?}/$patch.patch"
    git apply "$backup/$patch.patch"
  done
  git diff --check
  xvfb-run -a dbus-run-session -- cargo test --release --locked --offline -- --test-threads=1
  cargo build --release --locked --features wayland,portal,engine-plugins --bin uuremote-server
)
```

默认功能测试和额外功能构建分开记录。隔离输入回放使用测试二进制和独立 Xvfb。不要替换未构建的可选插件。部署前核对正在运行的正确用户服务，保留独立恢复通道，准备有版本保护的定时回退。替换前核对旧按钮与启动器，匹配才移入备份。仅在允许中断时重启开源端的用户服务。

## 回退

回退会断开该入口的桌面与终端。先确认用户允许中断，审核匹配备份目录内的 `stage.sh` 和校验文件。复核运行程序和安装程序均等于候选版。只有确需回退时才在对应目录执行 `bash ./stage.sh rollback manual`。本例会恢复保留手机补丁的旧原生版，不会重新安装悬浮栏。旧版可能再现切回失败。重连后检查运行文件、实际画面、输入及定时器状态。

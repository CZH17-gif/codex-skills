# 定制开源端的维护与回退

仅适用于已经部署该版本的 Ubuntu X11 主机。公开 Skill 提供检查和复验流程，未包含主机私有补丁、可执行文件或安装器。仅安装 Skill 不会改变 UU 功能。

## 识别和定位

- 原版曾出现切回时标签改变、视频不变。定制版向客户端提供一条固定尺寸的视频流，切屏按钮请求服务更换实际采集区域。观察当前屏独有标记，不能仅凭按钮文字确认。若有两个常规标签，先核对版本、布局及按钮安装。
- 等宽双屏采用较大高度。实测 1920×1080 与 1920×1200 共用 1920×1200 画布，短屏上下各补 60 像素，输入映射扣除黑边并加上 X11 屏幕原点。布局改变后复测两屏边缘附近的无害控件。未满足条件时可能退回上游多屏路径。
- 输入补丁在已解锁的 X11 桌面收到多字符提交且粘贴通道可用时尝试整段粘贴。普通应用用 Ctrl+V，识别到终端时用 Ctrl+Shift+V。单字符、锁屏或通道不可用走原有路径。客户端分段方式会影响选择。已发出粘贴后不要因未确认而自动重发。不要假定任意剪贴板格式都能恢复。
- 记录测试框是否清空、每次独立操作及结果。可对齐粘贴事件数、服务处理的字符数和最终长度，不采集真实输入内容。服务报告已提供文本不保证目标应用收到相同文本。分别排查手机提交、主机注入和应用处理。

## 核对本机留存材料

在当前用户的 `~/.local/state/uuremote/host-backups/display-*` 中查找带 `accepted` 的备份。先运行 [check-custom-host.sh](../scripts/check-custom-host.sh)。匹配只说明与留存文件一致，不能替代来源审核。缺失或多份匹配时不要默认选最新目录。

| 留存文件 | 用途 |
| --- | --- |
| `before`、`before.sha256` | 原程序，已含手机输入补丁 |
| `candidate`、`candidate.sha256` | 与运行程序和用户安装的 uuremote-server 比对 |
| `button.py`、`uu-screen-switch.desktop` | 分别比对用户 bin 目录的 uu-screen-switch 和 applications 目录的启动器 |
| `mobile.patch`、`display.patch` | 输入和切屏的本地变更，按此顺序应用 |
| `stage.sh`、`README.md` | 先读本地说明并审核脚本，避免执行来历不明的文件 |

## 需要重建时

仅在有相应授权、补丁齐全时使用隔离的干净源码树。此例基于 [uu-remote-linux 0.2.85](https://github.com/VallierDev/uu-remote-linux/tree/cea37f4b96895e60ee6c63b6df53dc2a78ddd6e5)。逐步执行，任一步失败即停止。其他提交先检查兼容性。以下 `backup` 指已核实的备份目录绝对路径。

```bash
(
  set -eu
  test "$(git rev-parse HEAD)" = cea37f4b96895e60ee6c63b6df53dc2a78ddd6e5
  test -z "$(git status --porcelain)"
  for patch in mobile display; do
    git apply --check "${backup:?}/$patch.patch"
    git apply "$backup/$patch.patch"
  done
  xvfb-run -a dbus-run-session -- cargo test --release --locked --offline -- --test-threads=1
  cargo build --release --locked --features wayland,portal,engine-plugins --bin uuremote-server
)
```

上述测试使用默认功能，单独构建启用了额外功能。部署前保留现有文件及校验值、备用连接和独立定时回退。只在核实运行版本且允许中断时替换。重连后检查进程、两屏画面、输入位置和真机输入。保存各项结果，不把备份标记当成手机验收。

## 手动回退

重启用户服务会中断该入口的桌面和终端。先确认可以中断、另有恢复通道，且不会覆盖后续更新。在唯一匹配的已审核目录中检查 `sha256sum -c before.sha256 candidate.sha256`，并复核运行程序与安装文件均等于候选版。确定要回退时才在该目录执行 `bash ./stage.sh rollback manual`。本例脚本恢复原程序，仅移除与备份一致的按钮和启动器，然后重启用户服务。重新连接，核实运行程序、安装文件与原备份一致，检查备用入口和定时器状态。旧版可能恢复原来的切屏问题。

"""Build a self-contained configuration archive; use Android's system shell/tools."""
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[2]
assets = root / 'app/src/main/assets'
assets.mkdir(parents=True, exist_ok=True)
files = {
    'SYMLINKS.txt': '/system/bin/sh←bin/sh\n',
    'etc/labrc': '''# Termux Lab interactive shell defaults. User settings are preserved.
PS1='Lab:${PWD##*/} $ '
export PS1
if [ -z "$LAB_WELCOMED" ]; then
  printf '\\033[1;36mTermux Lab · 独立基础版\\033[0m\\n'
  printf '多会话 / 文件操作 / Shell 脚本 / 双排快捷键\\n'
  printf '输入 lab-help 查看帮助。此版暂不提供 pkg / apt 软件包管理。\\n\\n'
fi
LAB_WELCOMED=1
export LAB_WELCOMED
if [ -r "$HOME/.labrc" ]; then . "$HOME/.labrc"; fi
''',
    'bin/lab-help': '''#!/system/bin/sh
cat <<'HELP'
Termux Lab · 独立基础版 1

常用命令：pwd、ls、cd、mkdir、cp、mv、rm、cat、grep、find、vi。
会话：第三排“新建会话”可直接创建；左侧抽屉的原有入口也保留。
切换：点击可拖动的“会话”悬浮球，再点选会话；位置会自动保存。
键盘：第三排“打开键盘”可直接唤出输入法。
快捷键：CTRL、ALT、TAB、ESC、方向键；音量减键也可组合使用。
文件：主目录位于本应用的私有目录，不与原版 Termux 共用。
自定义：编辑 ~/.labrc 添加别名、提示符和启动命令。
信息：lab-info 显示独立包名、主目录和工具目录。

本版使用 Android 系统 Shell / Toybox；不是 Bash / GNU 完整环境。
暂不提供 pkg / apt，未配置原版软件源，也未复制原版工具或凭据。
命令可用性取决于 Android 系统；安装插件和开发工具需后续适配。
HELP
''',
    'bin/lab-info': '''#!/system/bin/sh
printf 'Termux Lab 0.118.0-lab.1\\nPackage: io.github.local.termux\\n'
printf 'HOME: %s\\nPREFIX: %s\\nSHELL: %s\\n' "$HOME" "$PREFIX" "$SHELL"
id
''',
    'bin/pkg': '''#!/system/bin/sh
printf '%s\\n' '此独立基础版尚未适配软件包管理，不能使用原版 Termux 软件源。' >&2
exit 1
''',
    'bin/apt': '''#!/system/bin/sh
printf '%s\\n' '此独立基础版尚未适配 apt。输入 lab-help 查看当前功能。' >&2
exit 1
''',
    'share/lab-version': '0.118.0-lab.1\n',
}
with zipfile.ZipFile(assets / 'lab-bootstrap.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for directory in ['bin/', 'etc/', 'tmp/', 'lib/', 'share/']:
        z.writestr(directory, '')
    for name, content in files.items():
        z.writestr(name, content)
print('Created isolated system-shell bootstrap')

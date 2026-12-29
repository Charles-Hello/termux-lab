"""Make the verified, freshly installed Lab userland the default for new sessions."""
from pathlib import Path
import json
import shlex
import subprocess
import tomllib

LAB='/data/data/io.github.local.termux/files'
VIRTUAL='/data/data/com.termux/files/usr'
LAUNCH=LAB+'/usr/bin/lab-dev'

def root(cmd, content=None):
    return subprocess.run(['su','-M','-c',cmd],input=content,text=True,capture_output=True,check=True).stdout

def write(path, content, mode=0o700):
    root('mkdir -p '+shlex.quote(str(Path(path).parent))+'; cat > '+shlex.quote(path),content)
    root('chmod '+oct(mode)[2:]+' '+shlex.quote(path)+'; chown 10671:10671 '+shlex.quote(path)+'; restorecon -D '+shlex.quote(path))

assert 'LAB_BUILD_VERIFICATION_COMPLETE' in root('cat '+LAB+'/dev/var/log/verify.log')
root('mkdir -p '+LAB+'/dev/backups; chown 10671:10671 '+LAB+'/dev/backups; chmod 700 '+LAB+'/dev/backups')
for rel in ['home/.bashrc','home/.labrc','usr/bin/codex','usr/bin/codex-full','usr/bin/pkg','usr/bin/apt','home/.codex/config.toml']:
    dest=LAB+'/dev/backups/'+rel.replace('/','_')
    root('test -e '+dest+' || cp -p '+LAB+'/'+rel+' '+dest)

guard=f'''#!/system/bin/sh
if [ "${{LAB_DEV_ENV:-}}" != 1 ]; then
    exec '{LAUNCH}' "$0" "$@"
fi
'''
native=VIRTUAL+'/bin/codex'
write(LAB+'/home/bin/codex',guard+f'''export CODEX_SELF_EXE='{native}'
exec "$CODEX_SELF_EXE" --no-daemon "$@"
''')
write(LAB+'/home/bin/codex-full',guard+f'''export CODEX_SELF_EXE='{native}'
exec "$CODEX_SELF_EXE" --no-daemon --sandbox danger-full-access --ask-for-approval never --cd "$HOME/projects" "$@"
''')
write(LAB+'/home/bin/gradle',guard+f'''export JAVA_HOME='{VIRTUAL}/lib/jvm/java-21-openjdk'
export GRADLE_OPTS="${{GRADLE_OPTS:-}} -Dorg.gradle.native=false -Dorg.gradle.vfs.watch=false"
exec "$HOME/.local/opt/gradle-9.2.1/bin/gradle" "$@"
''')
for name in ['codex','codex-full']:
    write(LAB+'/usr/bin/'+name,f'#!/system/bin/sh\nexec "{LAB}/home/bin/{name}" "$@"\n')
for name in ['pkg','apt','apt-get']:
    write(LAB+'/usr/bin/'+name,f'#!/system/bin/sh\nexec "{LAUNCH}" "{VIRTUAL}/bin/{name}" "$@"\n')

shell=f'''# Lab's independently installed development environment.
if [ "${{LAB_DEV_ENV:-}}" = 1 ]; then
    . "$PREFIX/etc/lab-dev.bashrc"
else
    case $- in
        *i*) exec '{LAUNCH}' ;;
        *) . '{LAB}/usr/etc/codex-lab-env' ;;
    esac
fi
'''
write(LAB+'/home/.bashrc',shell,0o600)
write(LAB+'/home/.labrc',shell,0o600)

launcher=root('cat '+LAUNCH)
launcher=launcher.replace("# All com.termux paths below",f'''if [ "${{LAB_DEV_ENV:-}}" = 1 ]; then
    if [ "$#" -eq 0 ]; then
        exec '{VIRTUAL}/bin/bash' --noprofile --rcfile '{VIRTUAL}/etc/lab-dev.bashrc' -i
    fi
    exec "$@"
fi
# All com.termux paths below''')
launcher=launcher.replace('PATH="$lab_base/home/bin:$lab_base/home/.local/bin:', 'PATH="$lab_base/home/bin:$lab_base/home/.local/bin:$lab_base/home/.npm-global/bin:')
# Child login shells, including those used by coding agents, inherit this marker.
write(LAUNCH,launcher)

config=root('cat '+LAB+'/home/.codex/config.toml')
config=config.replace(LAB+'/usr',VIRTUAL)
tomllib.loads(config)
write(LAB+'/home/.codex/config.toml',config,0o600)
write(LAB+'/usr/bin/lab-help',f'''#!/system/bin/sh
cat <<'HELP'
Termux Lab · 独立开发环境
新会话默认进入独立安装的开发环境，原版 Termux 的文件不受影响。
pkg install 软件名 / pkg upgrade：安装或升级官方软件包。
codex-full：按已配置的完整访问模式启动 Codex。
clang、clang++、java、javac、gradle、cmake、ninja、node、npm、python、uv、adb 均已安装。
Android SDK：~/Android/Sdk；编译验证项目：~/projects/lab-environment-check。
旧会话输入 lab-dev 进入新环境；新会话会自动进入。
环境使用 PRoot 将官方路径映射到本应用，实际文件保存在本应用 files/dev 内。
HELP
''')
root('test -e '+LAB+'/home/android-sdk || ln -s Android/Sdk '+LAB+'/home/android-sdk; chown -h 10671:10671 '+LAB+'/home/android-sdk; restorecon -D '+LAB+'/home/android-sdk')
print('Fresh developer environment activated for new Lab sessions and codex-full.')

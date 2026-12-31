"""Legacy CLI: route all installation writes through the validated installer."""
from install_all import main

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        raise SystemExit(f'安装失败：{exc}')

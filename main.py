"""Super Mario course project entry point."""

import argparse
import os


def main():
    parser = argparse.ArgumentParser(description="超级玛丽 · 像素冒险")
    parser.add_argument("--headless", action="store_true", help="使用无窗口模式")
    parser.add_argument("--frames", type=int, default=0, help="运行指定帧数后退出，0 为不限")
    parser.add_argument("--screenshot", help="退出前保存 PNG 截图")
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames 不能为负数")
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
    from mario.app import GameApp

    GameApp().run(frame_limit=args.frames, screenshot=args.screenshot)


if __name__ == "__main__":
    main()

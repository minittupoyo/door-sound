#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""ドアの開閉を検知して音声を再生するプログラム."""

from dataclasses import dataclass
import logging
from pathlib import Path
import random
import signal
import sys
import time
from typing import Optional

import RPi.GPIO as GPIO
import pygame


@dataclass
class Config:
    script_dir: Path = Path(__file__).resolve().parent
    test_mode: bool = True
    door_sensor_pin: int = 11
    debounce_time_s: float = 0.2
    polling_interval_s: float = 0.02
    allowed_extensions: tuple[str, ...] = (".wav", ".mp3", ".flac")

    @property
    def sounds_dir(self) -> Path:
        return self.script_dir / "sounds"

    @property
    def log_dir(self) -> Path:
        return self.script_dir / "logs"


def setup_logger(config: Config) -> logging.Logger:
    logger = logging.getLogger("DoorSound")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if config.test_mode:
        config.log_dir.mkdir(parents=True, exist_ok=True)
        log_file = config.log_dir / f"door_sound_{time.strftime('%Y%m%d_%H%M%S')}.log"
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        logger.info("ログファイルを生成しました: %s", log_file)

    return logger


class SoundPlayer:
    def __init__(self, config: Config, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger
        self._initialized = False

    def initialize(self) -> None:
        try:
            pygame.mixer.init()
            self._initialized = True
            self.logger.info("Pygame mixerの初期化に成功しました。")
        except pygame.error as e:
            self.logger.error("Pygameミキサーの初期化に失敗しました: %s", e)
            self.logger.error("オーディオデバイスまたは依存ライブラリを確認してください。")
            raise

    def get_random_sound_file(self) -> Optional[Path]:
        if not self.config.sounds_dir.exists():
            self.logger.error("エラー: ディレクトリ '%s' が見つかりません。", self.config.sounds_dir)
            return None

        try:
            sound_files = [
                p for p in self.config.sounds_dir.iterdir()
                if p.is_file() and p.suffix.lower() in self.config.allowed_extensions
            ]
        except Exception as e:
            self.logger.error("サウンドファイルの検索中にエラーが発生しました: %s", e)
            return None

        if not sound_files:
            self.logger.error("エラー: ディレクトリ '%s' に対応音声ファイルが見つかりません。", self.config.sounds_dir)
            return None

        selected_file = random.choice(sound_files)
        self.logger.info("選択されたサウンドファイル: %s", selected_file.name)
        return selected_file

    def play(self, file_path: Path) -> None:
        if not self._initialized:
            self.logger.error("Pygame mixerが初期化されていません。")
            return

        try:
            pygame.mixer.music.load(str(file_path))
            pygame.mixer.music.play()
            self.logger.info("再生中: %s", file_path.name)
        except pygame.error as e:
            self.logger.error("サウンド再生エラー '%s': %s", file_path, e)

    def quit(self) -> None:
        if self._initialized:
            try:
                pygame.mixer.quit()
            except Exception:
                pass
            self._initialized = False


class DoorSensor:
    def __init__(self, config: Config, logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger
        self.pin = config.door_sensor_pin
        self._setup_done = False

    def setup(self) -> None:
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(self.pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
        self._setup_done = True

    def read_state(self) -> int:
        return GPIO.input(self.pin)

    def cleanup(self) -> None:
        if self._setup_done:
            try:
                GPIO.cleanup()
            except Exception:
                pass
            self._setup_done = False


class DoorSoundApp:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.logger = setup_logger(config)
        self.player = SoundPlayer(config, self.logger)
        self.sensor = DoorSensor(config, self.logger)
        self._running = False

    def _setup_signal_handlers(self) -> None:
        def handler(signum: int, frame: object) -> None:
            self.logger.info("シグナル %s を受信しました。終了処理を開始します...", signum)
            self.stop()
            sys.exit(0)

        signal.signal(signal.SIGTERM, handler)
        signal.signal(signal.SIGINT, handler)

    def start(self) -> None:
        self.logger.info("=== ドアサウンドプログラム開始 ===")
        self.logger.info("テストモード: %s", "有効" if self.config.test_mode else "無効")

        self._setup_signal_handlers()
        self.player.initialize()
        self.sensor.setup()

        self._running = True
        self.logger.info("ドアセンサー監視中... (Ctrl+Cで終了)")

        previous_raw = self.sensor.read_state()
        last_stable = previous_raw
        last_raw_change_time = time.time()

        initial_status = "閉まりました" if last_stable == GPIO.LOW else "開きました"
        self.logger.info("[%s] ドアが%s (初期状態)", time.strftime("%H:%M:%S"), initial_status)

        try:
            while self._running:
                current_raw = self.sensor.read_state()
                now = time.time()

                if current_raw != previous_raw:
                    last_raw_change_time = now

                if (now - last_raw_change_time) >= self.config.debounce_time_s:
                    if current_raw != last_stable:
                        last_stable = current_raw
                        time_str = time.strftime("%H:%M:%S")

                        if last_stable == GPIO.HIGH:
                            self.logger.info("[%s] ドアが開きました", time_str)
                            sound_file = self.player.get_random_sound_file()
                            if sound_file:
                                self.player.play(sound_file)
                        else:
                            self.logger.info("[%s] ドアが閉まりました", time_str)

                previous_raw = current_raw
                time.sleep(self.config.polling_interval_s)

        except KeyboardInterrupt:
            self.logger.info("ユーザー割り込みにより停止します。")
        except Exception as e:
            self.logger.error("予期せぬエラーが発生しました: %s", e, exc_info=True)
            raise
        finally:
            self.stop()

    def stop(self) -> None:
        if self._running:
            self._running = False
        self.sensor.cleanup()
        self.player.quit()
        self.logger.info("リソースを解放しました。")


def main() -> None:
    config = Config()
    app = DoorSoundApp(config)
    try:
        app.start()
    except SystemExit:
        pass
    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    main()

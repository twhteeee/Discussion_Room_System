"""Sends the open signal to the door lock through a relay on a GPIO pin."""
import config


class MockLock:
    def open(self):
        print(f"[mock lock] door open for {config.UNLOCK_SECONDS:g} seconds")


class GpioLock:
    def __init__(self):
        from gpiozero import OutputDevice      # only on the Pi: sudo apt install python3-gpiozero python3-lgpio
        # initial_value=False keeps the door locked while the program starts
        self.relay = OutputDevice(config.LOCK_PIN, active_high=config.LOCK_ACTIVE_HIGH, initial_value=False)

    def open(self):
        # One pulse in the background; the lock closes again by itself
        self.relay.blink(on_time=config.UNLOCK_SECONDS, off_time=0, n=1, background=True)


def get_lock():
    return {"mock": MockLock, "gpio": GpioLock}[config.LOCK_DRIVER]()

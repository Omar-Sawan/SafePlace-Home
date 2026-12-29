"""Print the live PIR level and duration on GPIO25, physical pin 22."""
import time
import lgpio

def main():
    handle = lgpio.gpiochip_open(0)
    try:
        lgpio.gpio_claim_input(handle, 25)
        previous = None
        print("PIR test. Wait 60 seconds after power-up. Ctrl+C ends the test.")
        while True:
            bit = lgpio.gpio_read(handle, 25)
            now = time.monotonic()
            if bit != previous:
                if previous is not None:
                    print(f"Previous state lasted {now - start:.1f} s")
                start = now
                previous = bit
                state = "HIGH / motion signal" if bit else "LOW / idle"
                print(time.strftime("%H:%M:%S"), state, flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        lgpio.gpiochip_close(handle)

if __name__ == "__main__":
    main()

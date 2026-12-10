
import os
import sys
import time

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

DEFAULT_URL = "https://apexreader-yknmrt5cexmcn5lwsytpyw.streamlit.app/"
STREAMLIT_URL = (
    os.environ.get("STREAMLIT_APP_URL", "").strip() or DEFAULT_URL
)

WAKE_BUTTON_XPATH = (
    "//*[self::button or @role='button']"
    "[contains("
    "translate(normalize-space(.),"
    "'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
    "'abcdefghijklmnopqrstuvwxyz'),"
    "'get this app back up')]"
)

SLEEP_MARKERS = (
    "get this app back up",
    "this app has gone to sleep",
)

def build_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-extensions")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-background-networking")
    options.add_argument("--disable-background-timer-throttling")

    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(60)
    driver.set_script_timeout(30)

    return driver


def find_wake_button(driver):
    """Find the Streamlit wake button in the main page or an iframe."""

    driver.switch_to.default_content()

    try:
        elements = driver.find_elements(By.XPATH, WAKE_BUTTON_XPATH)

        for element in elements:
            if element.is_displayed() and element.is_enabled():
                return element

        frames = driver.find_elements(By.TAG_NAME, "iframe")

        for frame in frames:
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(frame)

                elements = driver.find_elements(
                    By.XPATH, WAKE_BUTTON_XPATH
                )

                for element in elements:
                    if element.is_displayed() and element.is_enabled():
                        return element

            except WebDriverException:
                continue

    except WebDriverException:
        pass

    driver.switch_to.default_content()
    return None


def app_is_ready(driver):
    """Check that Streamlit has left its sleep screen."""

    try:
        driver.switch_to.default_content()

        ready = driver.execute_script("""
            const root = document.querySelector(
                '[data-testid="stAppViewContainer"]'
            );

            const body = document.body;
            if (!root || !body) return false;

            const text = body.innerText.toLowerCase();

            if (
                text.includes("get this app back up") ||
                text.includes("this app has gone to sleep")
            ) {
                return false;
            }

            if (
                text.includes("this app has encountered an error")
            ) {
                return false;
            }

            return document.readyState === "complete";
        """)

        return bool(ready)

    except WebDriverException:
        return False


def save_diagnostics(driver):
    """Save failure evidence for GitHub Actions."""

    try:
        driver.switch_to.default_content()

        driver.save_screenshot("streamlit-failure.png")

        body = driver.find_element(By.TAG_NAME, "body").text

        with open(
            "streamlit-failure.txt",
            "w",
            encoding="utf-8"
        ) as file:
            file.write("URL: " + driver.current_url + "\n")
            file.write("TITLE: " + driver.title + "\n\n")
            file.write(body[:10000])

        print("Failure diagnostics saved.")

    except WebDriverException as exc:
        print(f"Could not save diagnostics: {exc}")


def wake_once(driver):
    print(f"Opening Streamlit app: {STREAMLIT_URL}")

    try:
        driver.get(STREAMLIT_URL)
    except TimeoutException:
        print("Initial page-load timeout. Checking page anyway...")

    print(f"Page title: {driver.title!r}")

    deadline = time.monotonic() + 90
    button = None

    while time.monotonic() < deadline:
        button = find_wake_button(driver)

        if button is not None:
            break

        if app_is_ready(driver):
            print("Application is already awake.")
            return True

        time.sleep(1)

    if button is None:
        print("No wake button found and application is not verified.")

        save_diagnostics(driver)
        return False

    print("Streamlit sleep button detected.")

    try:
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});",
            button
        )

        time.sleep(1)

        try:
            button.click()

        except (
            ElementClickInterceptedException,
            StaleElementReferenceException
        ):
            button = find_wake_button(driver)

            if button is None:
                print("Wake button disappeared before clicking.")
            else:
                driver.execute_script(
                    "arguments[0].click();",
                    button
                )

    except WebDriverException as exc:
        print(f"Wake-button click failed: {exc}")
        save_diagnostics(driver)
        return False

    driver.switch_to.default_content()

    print("Wake button clicked. Waiting for Streamlit...")

    deadline = time.monotonic() + 150

    while time.monotonic() < deadline:

        if app_is_ready(driver):
            print("SUCCESS: Streamlit application is awake.")
            return True

        time.sleep(2)

    print("ERROR: Application did not pass wake verification.")

    save_diagnostics(driver)
    return False


def main():

    max_attempts = 2

    for attempt in range(1, max_attempts + 1):

        print(f"\n--- ATTEMPT {attempt}/{max_attempts} ---")

        driver = None

        try:
            driver = build_driver()

            print("Chrome successfully started.")
            print(f"Chrome version: {driver.capabilities.get('browserVersion')}")

            if wake_once(driver):
                print("\nWAKE-UP COMPLETED SUCCESSFULLY.")
                return

        except WebDriverException as exc:

            print(
                f"WebDriver failure: "
                f"{type(exc).__name__}: {exc}"
            )

            if driver is not None:
                save_diagnostics(driver)

        finally:

            if driver is not None:
                try:
                    driver.quit()
                except WebDriverException:
                    pass

                print("Chrome session closed.")

        if attempt < max_attempts:
            print("Retrying in 10 seconds...")
            time.sleep(10)

    print("\nFATAL: Failed to wake Streamlit after all attempts.")
    sys.exit(1)


if __name__ == "__main__":
    main()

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
from selenium.webdriver.support.ui import WebDriverWait

DEFAULT_URL = "https://apexreader-yknmrt5cexmcn5lwsytpyw.streamlit.app/"
STREAMLIT_URL = (os.environ.get("STREAMLIT_APP_URL") or "").strip() or DEFAULT_URL

WAKE_BUTTON_XPATH = (
    "//*[(self::button or @role='button') and contains("
    "translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
    "'get this app back up')]"
)


def build_driver() -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(60)
    return driver


def find_wake_button(driver: webdriver.Chrome, timeout: int = 20):
    """Find a visible, enabled wake button in main content or any iframe."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        driver.switch_to.default_content()
        for el in driver.find_elements(By.XPATH, WAKE_BUTTON_XPATH):
            if el.is_displayed() and el.is_enabled():
                return el

        for frame in driver.find_elements(By.TAG_NAME, "iframe"):
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(frame)
                for el in driver.find_elements(By.XPATH, WAKE_BUTTON_XPATH):
                    if el.is_displayed() and el.is_enabled():
                        return el
            except WebDriverException:
                continue

        time.sleep(0.5)

    driver.switch_to.default_content()
    return None


def wake_once(driver: webdriver.Chrome) -> bool:
    """Load the Streamlit app and click the wake button if the app is sleeping."""
    driver.get(STREAMLIT_URL)
    print(f"Loaded: {STREAMLIT_URL} | Title: {driver.title!r}")

    button = find_wake_button(driver, timeout=20)
    if button is None:
        driver.switch_to.default_content()
        body_text = driver.find_element(By.TAG_NAME, "body").text.strip()
        print("No wake-up button found within timeout.")
        print(f"Page text preview: {body_text[:200]!r}")
        return "sleep" not in body_text.lower() and "zzzz" not in body_text.lower()

    print(f"Wake-up button found: {button.text.strip()!r}. Clicking...")
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
    time.sleep(0.5)

    try:
        button.click()
    except (ElementClickInterceptedException, StaleElementReferenceException):
        refreshed = find_wake_button(driver, timeout=10)
        if refreshed is None:
            return False
        driver.execute_script("arguments[0].click();", refreshed)

    driver.switch_to.default_content()
    print("Clicked wake button. Waiting up to 90s for wake transition...")
    try:
        WebDriverWait(driver, 90).until(
            lambda d: find_wake_button(d, timeout=2) is None
        )
        print("Wake-up button cleared; app wake sequence triggered.")
        return True
    except TimeoutException:
        print("Wake-up button remained visible after 90s.")
        return False


def main() -> None:
    max_attempts = 2
    for attempt in range(1, max_attempts + 1):
        print(f"--- Attempt {attempt} of {max_attempts} ---")
        driver = None
        try:
            driver = build_driver()
            if wake_once(driver):
                return
        except WebDriverException as exc:
            print(f"WebDriver error on attempt {attempt}: {type(exc).__name__}: {exc}")
        finally:
            if driver is not None:
                try:
                    driver.switch_to.default_content()
                    driver.quit()
                except WebDriverException:
                    pass
                print("Browser session closed.")

        if attempt < max_attempts:
            print("Waiting 5 seconds before retrying...")
            time.sleep(5)

    print("Failed to wake or verify the app after all attempts.")
    sys.exit(1)


if __name__ == "__main__":
    main()

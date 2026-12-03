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
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

DEFAULT_URL = "https://apexreader-yknmrt5cexmcn5lwsytpyw.streamlit.app/"
STREAMLIT_URL = (os.environ.get("STREAMLIT_APP_URL") or "").strip() or DEFAULT_URL

WAKE_BUTTON_XPATH = (
    "//button[contains(translate(normalize-space(.), "
    "'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), "
    "'get this app back up')]"
)


def build_driver() -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    return webdriver.Chrome(options=options)


def wake_once(driver: webdriver.Chrome) -> bool:
    """Attempt to load the app and click the wake button if present.

    Returns True if the app is awake or the wake button was clicked and disappeared.
    Returns False if the wake button stayed visible after clicking.
    """
    driver.set_page_load_timeout(30)
    driver.get(STREAMLIT_URL)
    print(f"Loaded: {STREAMLIT_URL} | Title: {driver.title!r}")

    wait = WebDriverWait(driver, 15)
    try:
        button = wait.until(EC.element_to_be_clickable((By.XPATH, WAKE_BUTTON_XPATH)))
    except TimeoutException:
        print("No wake-up button found within timeout; assuming app is already awake.")
        return True

    print("Wake-up button found. Scrolling into view and clicking...")
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
    time.sleep(0.5)

    try:
        button.click()
    except (ElementClickInterceptedException, StaleElementReferenceException):
        refreshed_button = wait.until(
            EC.presence_of_element_located((By.XPATH, WAKE_BUTTON_XPATH))
        )
        driver.execute_script("arguments[0].click();", refreshed_button)

    try:
        WebDriverWait(driver, 20).until(
            EC.invisibility_of_element_located((By.XPATH, WAKE_BUTTON_XPATH))
        )
        print("Wake-up button disappeared; app wake sequence triggered.")
        return True
    except TimeoutException:
        print("Wake-up button remained visible after clicking.")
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
            print(f"WebDriver error on attempt {attempt}: {exc}")
        finally:
            if driver is not None:
                driver.quit()
                print("Browser session closed.")

        if attempt < max_attempts:
            print("Waiting 5 seconds before retrying...")
            time.sleep(5)

    print("Failed to wake or verify the app after all attempts.")
    sys.exit(1)


if __name__ == "__main__":
    main()

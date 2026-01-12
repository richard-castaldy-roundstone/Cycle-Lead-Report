import os
import time
import re
import smtplib
import sys
import logging
import keyring
import keyring.backend
from email.message import EmailMessage
import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
from webdriver_manager.firefox import GeckoDriverManager
from dotenv import load_dotenv
class NullKeyring(keyring.backend.KeyringBackend):
    priority = 1
    def get_password(self, servicename, username): return None
    def set_password(self, servicename, username, password): pass
    def delete_password(self, servicename, username): pass
keyring.set_keyring(NullKeyring())
log_file = r"c:/Users/richard.castaldy_rou/Documents/Python Files/cycle_report_debug.log"
logging.basicConfig(filename=log_file, level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
load_dotenv()
APP_USERNAME = os.getenv("APP_USERNAME")
APP_PASSWORD = os.getenv("APP_PASSWORD")
APP_PASSWORD2 = os.getenv("APP_PASSWORD2")
EMAIL_USER = os.getenv("EMAIL_USERNAME")
EMAIL_PASS = os.getenv("EMAIL_APP_PASSWORD")
email_map = {
    "BSC": "ds+a70be4f7403ca8d4726b5194cfad10e3@klipfoliodata.com",
    "TDC": "ds+b690781fdfdba74da960498014bd12c7@klipfoliodata.com",
    "CFN": "ds+c73a50495c15130cda878d12f557f932@klipfoliodata.com",
    "LCT": "ds+17294b788cf5dffb76547014200fb63f@klipfoliodata.com",
    "EAG": "ds+a6e934c59bb03aba68d42df8ffa2aff6@klipfoliodata.com"
}
def scrape_report(url, report_id, username, password, login_type='LoginTypeCorporate', max_attempts=3):
    attempt = 0
    while attempt < max_attempts:
        attempt += 1
        logging.info(f"[{url}] Attempt {attempt} starting...")
        driver = None
        try:
            firefox_options = Options()
            firefox_options.add_argument("--headless")
            firefox_options.add_argument("--no-sandbox")
            firefox_options.add_argument("--disable-dev-shm-usage")
            service = Service(GeckoDriverManager().install())
            driver = webdriver.Firefox(service=service, options=firefox_options)
            wait = WebDriverWait(driver, 60)
            driver.get(url)
            username_input = wait.until(EC.presence_of_element_located((By.NAME, 'ctl00$maincontent$Username')))
            password_input = driver.find_element(By.NAME, 'ctl00$maincontent$Password')
            username_input.send_keys(username)
            password_input.send_keys(password)
            driver.find_element(By.NAME, 'ctl00$maincontent$LoginButton').click()
            wait.until(EC.presence_of_element_located((By.NAME, '__VIEWSTATE')))
            driver.find_element(By.NAME, 'ctl00$maincontent$LoginType').send_keys(login_type)
            driver.find_element(By.NAME, 'ctl00$maincontent$LoginButton').click()
            report_url = f'{url}/reports/LoansReport.aspx?reportid={report_id}'
            driver.get(report_url)
            wait.until(EC.presence_of_element_located((By.NAME, '__VIEWSTATE')))
            wait.until(EC.element_to_be_clickable((By.NAME, 'ctl00$maincontent$ShowFullReport'))).click()
            wait.until(EC.element_to_be_clickable((By.NAME, 'ctl00$maincontent$Button'))).click()
            time.sleep(10)
            wait.until(EC.presence_of_element_located((By.CLASS_NAME, 'Message')))
            partial_soup = BeautifulSoup(driver.page_source, 'html.parser')
            message_div = partial_soup.find('div', class_='Message')
            expected_row_count = 0
            if message_div:
                match = re.search(r'Loans Count:\s*(\d+)', message_div.text)
                expected_row_count = int(match.group(1)) if match else 0
            logging.info(f"Expected row count: {expected_row_count}")
            def wait_for_full_table(d):
                soup = BeautifulSoup(d.page_source, 'html.parser')
                table = soup.find('table', class_=lambda v: v and 'DataTable' in v and 'FixedHeader' in v)
                if not table: return False
                rows = table.find('tbody').find_all('tr')
                current_count = len(rows)
                if expected_row_count == 0: return current_count > 0
                return current_count >= expected_row_count
            WebDriverWait(driver, 300, poll_frequency=2).until(wait_for_full_table)
            final_soup = BeautifulSoup(driver.page_source, 'html.parser')
            table = final_soup.find('table', class_=lambda v: v and 'DataTable' in v and 'FixedHeader' in v)
            header = [td.get_text(strip=True) for td in table.find('thead').find_all('td')]
            tbody_rows = table.find('tbody').find_all('tr')
            data_rows = []
            for tr in tbody_rows:
                cells = tr.find_all('td')
                if len(cells) == len(header):
                    data_rows.append([c.get_text(strip=True) for c in cells])
            df = pd.DataFrame(data_rows, columns=header)
            logging.info(f"Successfully scraped {len(df)} rows.")
            return df
        except Exception as e:
            logging.error(f"Error on attempt {attempt}: {str(e)}")
            if attempt == max_attempts: raise
        finally:
            if driver: driver.quit()
        time.sleep(5)
def send_email(file_path, to_email, subject):
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = EMAIL_USER
    msg['To'] = to_email
    msg.set_content(f"Attached is the file: {os.path.basename(file_path)}")
    with open(file_path, 'rb') as f:
        msg.add_attachment(f.read(), maintype='application', subtype='octet-stream', filename=os.path.basename(file_path))
    with smtplib.SMTP('smtp.gmail.com', 587) as server:
        server.starttls()
        server.login(EMAIL_USER, EMAIL_PASS)
        server.send_message(msg)
if __name__ == "__main__":
    sites = [
        ('https://www.bisoncash.net/plm.net', 104, APP_PASSWORD, "BSC"),
        ('https://www.todaycash.net/plm.net', 167, APP_PASSWORD, "TDC"),
        ('https://www.cranefinance.net/plm.net', 160, APP_PASSWORD, "CFN"),
        ('https://www.lucentcash.net/plm.net', 91, APP_PASSWORD, "LCT"),
        ('https://apply.eagleadvance.com/plm.net/', 69, APP_PASSWORD2, "EAG"),
    ]
    save_path = r"c:/Users/richard.castaldy_rou/Documents/"
    for url, report_id, pwd, name in sites:
        try:
            print(f"Processing {name}...")
            df = scrape_report(url, report_id, APP_USERNAME, pwd)
            output_file = os.path.join(save_path, f"{name} Cycle Lead Report.csv")
            df.to_csv(output_file, index=False)
            recipient = email_map.get(name)
            if recipient:
                send_email(output_file, recipient, f"{name} Cycle Lead Report")
                print(f"Done: {name} sent to {recipient}")
                print(f"{name} Row Count: {len(df)}")
        except Exception as e:
            logging.critical(f"FATAL error processing {name}: {e}")
            print(f"Failed to process {name}. Check logs.")
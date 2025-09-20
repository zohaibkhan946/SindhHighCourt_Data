import json
import time
import random
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.common.action_chains import ActionChains

# Constants
CHROMEDRIVER_PATH = r"C:\chromedriver\chromedriver.exe"
BASE_URL = "https://cases.shc.gov.pk"
KARACHI_URL = f"{BASE_URL}/khi"

# Court options in dropdown
# The numbering system reflects the internal IDs used by the court website's API
# Primary High Courts: 1-4 (Main benches)
# Special Courts: 5-12 (Supreme Court and Tribunals)
# Additional High Courts: 13-14 (Secondary benches)
# Special Cases: -1 (All Sindh combined view)
COURT_OPTIONS = {
    # Primary High Court Benches
    "1": "Karachi",      # Main bench
    "2": "Hyderabad",    # First circuit bench
    "3": "Sukkur",       # Second circuit bench
    "4": "Larkana",      # Third circuit bench
    
    # Additional High Court Benches
    "13": "Mirpur Khas", # Fourth circuit bench
    "14": "Quetta",      # Fifth circuit bench
    
    # Special Courts and Tribunals
    "5": "Supreme Court",
    "6": "Apellate Tribunal In Land Revenue",
    "7": "Sindh Labour Appellate Tribunal(SLAT)",
    
    # Special Views
    "-1": "All Sindh"    # Combined view of all courts
}

METADATA = {
    "file_name": "SindhCourt.json",
    "created_on": datetime.now().strftime("%Y-%m-%d"),
    "source": "Sindh High Court Case Search Portal",
    "url": BASE_URL,
    "description": "Sindh High Court case metadata extracted from all major benches."
}

class CaseData:
    def __init__(self, sr_no: int, court: str):
        # Create a unique sr_no by prefixing with court code
        court_prefix = {
            "Karachi": "KHI",
            "Hyderabad": "HYD",
            "Sukkur": "SUK",
            "Larkana": "LRK",
            "Supreme Court": "SUP",
            "All Sindh": "SND",
            "Mirpur Khas": "MPK",
            "Quetta": "QTA",
            "Apellate Tribunal In Land Revenue": "ATL",
            "Sindh Labour Appellate Tribunal(SLAT)": "SLA"
        }
        prefix = court_prefix.get(court, "UNK")
        self.data = {
            "sr_no": f"{prefix}{sr_no:06d}",  # Format: COURT-PREFIX + 6-digit number
            "court": court,
            "case_name": "",
            "case_no": 0,
            "case_year": 0,
            "bench": "NA",
            "circuit_code": court,
            "case_title": "",
            "matter": "NA",
            "status": "Pending",
            "last_hearing": "NA",
            "next_date": "NA",
            "disposal_date": "NA",
            "tagline": "NA",
            "details": {
                "profile": {
                    "case_id": random.randint(8000, 9999),
                    "institution_date": "NA",
                    "disposal_date": "NA",
                    "disposal_bench": "NA",
                    "nature_of_disposal": "NA"
                },
                "last_hearing": {
                    "date": "NA",
                    "list": "NA",
                    "stage": "NA",
                    "bench": "NA",
                    "remarks": "NA"
                },
                "parties": [],
                "advocates": {
                    "applicant": [],
                    "respondent": []
                },
                "documents": {
                    "petition_memo": "NA",
                    "judgement_order": "NA"
                }
            }
        }

def get_driver(headless=True):
    """Get a configured Chrome driver with optimized settings."""
    options = webdriver.ChromeOptions()
    
    # Basic configuration
    if headless:
        options.add_argument("--headless=new")
    
    # Performance optimizations
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--start-maximized")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--ignore-certificate-errors")
    options.add_argument("--disable-blink-features=AutomationControlled")
    
    # Reduce memory usage
    options.add_argument("--js-flags=--expose-gc")
    options.add_argument("--enable-precise-memory-info")
    options.add_argument("--disable-default-apps")
    
    # Disable logging
    options.add_argument("--log-level=3")  # Only show fatal errors
    options.add_argument("--silent")
    options.add_experimental_option('excludeSwitches', ['enable-logging'])
    
    # Disable images and other media
    prefs = {
        "profile.managed_default_content_settings.images": 2,
        "profile.default_content_settings.popups": 0,
        "profile.managed_default_content_settings.media_stream": 2,
        "profile.managed_default_content_settings.notifications": 2,
        "profile.default_content_setting_values.cookies": 2,
        "profile.managed_default_content_settings.javascript": 1,
        "profile.managed_default_content_settings.plugins": 2,
        "profile.managed_default_content_settings.geolocation": 2,
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False
    }
    options.add_experimental_option("prefs", prefs)
    
    # Additional performance settings
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    
    # Create and return the driver with configured options
    for attempt in range(3):  # Try up to 3 times
        try:
            driver = webdriver.Chrome(service=Service(CHROMEDRIVER_PATH), options=options)
            driver.set_page_load_timeout(30)  # 30 second timeout for page loads
            return driver
        except Exception as e:
            print(f"[WARNING] Driver creation attempt {attempt + 1} failed: {e}")
            if attempt == 2:  # Last attempt
                raise
            time.sleep(2)  # Wait before retrying

def extract_case_profile(driver: webdriver.Chrome, wait: WebDriverWait) -> Dict:
    """Extract information from the Case Information table."""
    profile_data = {
        "case_id": "",
        "institution_date": "NA",
        "disposal_date": "NA",
        "disposal_bench": "NA",
        "nature_of_disposal": "NA",
        "valuation": "NA",
        "stay_grant_date": "NA",
        "stay_end_date": "NA",
        "last_hearing": {
            "date": "NA",
            "list": "NA",
            "stage": "NA",
            "bench": "NA",
            "remarks": "NA",
            "next_date": "NA"
        },
        "roster_discharge": {
            "date": "NA",
            "reason": "NA"
        },
        "future_fixation": {
            "date": "NA",
            "type": "NA"
        },
        "last_hg_aros": {
            "date": "NA",
            "officer": "NA"
        },
        "next_hg_aros": "NA",
        "fir": {
            "number": "NA",
            "year": "NA",
            "sections": "NA"
        }
    }
    
    try:
        # Wait for the detail view table to load
        detail_view = wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "table.detail-view"))
        )
        
        # Extract data from different sections
        for row in detail_view.find_elements(By.TAG_NAME, "tr"):
            try:
                # Check if it's a child table row
                if "kv-child-table-row" in row.get_attribute("class"):
                    child_table = row.find_element(By.CSS_SELECTOR, "table.kv-child-table")
                    cells = child_table.find_elements(By.TAG_NAME, "td")
                    headers = child_table.find_elements(By.TAG_NAME, "th")
                    
                    # Case Number & Institution/Disposal Dates
                    for header, cell in zip(headers, cells):
                        header_text = header.text.strip()
                        cell_text = cell.text.strip()
                        
                        if "Case No." in header_text:
                            # Extract case number info and valuation
                            lines = cell_text.split('\n')
                            case_info = lines[0].strip()
                            profile_data["case_id"] = case_info
                            
                            # Extract valuation if present
                            for line in lines:
                                if "Valuation:" in line:
                                    profile_data["valuation"] = line.replace("Valuation:", "").strip()
                            
                        elif "Institution" in header_text and cell_text:
                            # Extract dates
                            dates = cell_text.split('/')
                            if dates[0].strip():
                                profile_data["institution_date"] = dates[0].strip()
                            for date in dates:
                                if "Disposed" in date:
                                    disposal_info = date.strip()
                                    profile_data["disposal_date"] = disposal_info.split('(')[0].strip()
                                    profile_data["nature_of_disposal"] = "Disposed Of"
                                    
                        elif "Stay Grant/End Date" in header_text:
                            if cell_text:
                                dates = cell_text.split('/')
                                if len(dates) >= 2:
                                    profile_data["stay_grant_date"] = dates[0].strip()
                                    profile_data["stay_end_date"] = dates[1].strip()
                                    
                        elif "Last Hearing Detail" in header_text:
                            # Extract last hearing details
                            lines = cell_text.split('\n')
                            for line in lines:
                                line = line.strip()
                                if line.startswith("Date:"):
                                    profile_data["last_hearing"]["date"] = line.replace("Date:", "").strip()
                                elif line.startswith("List:"):
                                    profile_data["last_hearing"]["list"] = line.replace("List:", "").strip()
                                elif line.startswith("Stage:"):
                                    profile_data["last_hearing"]["stage"] = line.replace("Stage:", "").strip()
                                elif line.startswith("Bench:"):
                                    profile_data["last_hearing"]["bench"] = line.replace("Bench:", "").strip()
                                elif line.startswith("Other Info:"):
                                    profile_data["last_hearing"]["remarks"] = line.replace("Other Info:", "").strip()
                        
                        elif "Next Hearing Detail" in header_text:
                            if "Date:" in cell_text:
                                next_date = cell_text.split('\n')[0].replace("Date:", "").strip()
                                if "(not set)" not in next_date:
                                    profile_data["last_hearing"]["next_date"] = next_date
                                    
                        elif "Last Roster Discharged" in header_text:
                            lines = cell_text.split('\n')
                            for line in lines:
                                line = line.strip()
                                if line.startswith("Date:"):
                                    profile_data["roster_discharge"]["date"] = line.replace("Date:", "").strip()
                                elif line.startswith("Reason:"):
                                    profile_data["roster_discharge"]["reason"] = line.replace("Reason:", "").strip()
                                    
                        elif "Future Fixation" in header_text:
                            if cell_text and "(not set)" not in cell_text:
                                lines = cell_text.split('\n')
                                profile_data["future_fixation"]["date"] = lines[0].strip()
                                if len(lines) > 1:
                                    profile_data["future_fixation"]["type"] = lines[1].strip().strip('()')
                                    
                        elif "Last Hg(AdlReg OS/Dy Ex/Nazir)" in header_text:
                            if cell_text and "(not set)" not in cell_text:
                                parts = cell_text.split('(', 1)
                                if len(parts) == 2:
                                    profile_data["last_hg_aros"]["date"] = parts[0].strip()
                                    profile_data["last_hg_aros"]["officer"] = parts[1].rstrip(')').strip()
                                    
                        elif "Next Hg(AdlReg OS/Dy Ex/Nazir)" in header_text:
                            if cell_text and "(not set)" not in cell_text:
                                profile_data["next_hg_aros"] = cell_text.strip()
                                
                        elif "FIR No & Year" in header_text:
                            if cell_text and "(not set)" not in cell_text:
                                parts = cell_text.split('/')
                                if len(parts) == 2:
                                    profile_data["fir"]["number"] = parts[0].strip()
                                    profile_data["fir"]["year"] = parts[1].strip()
                                    
                        elif "Undersection(s)" in header_text:
                            if cell_text.strip():
                                profile_data["fir"]["sections"] = cell_text.strip()
                    
                    # Disposal Information
                    if "Disposal Date" in row.text:
                        for i, cell in enumerate(cells):
                            if "Disposing Bench" in cell.get_attribute("innerHTML"):
                                if i+1 < len(cells):
                                    profile_data["disposal_bench"] = cells[i+1].text.strip()
                            elif "Nature of Disposal" in cell.get_attribute("innerHTML"):
                                if i+1 < len(cells):
                                    nature = cells[i+1].text.strip()
                                    if nature:
                                        profile_data["nature_of_disposal"] = nature
            
            except Exception as e:
                print(f"[WARNING] Error parsing row in case profile: {e}")
                continue
                
    except Exception as e:
        print(f"[WARNING] Error extracting case profile: {e}")
    
    return profile_data



def click_tab(driver: webdriver.Chrome, wait: WebDriverWait, tab_name: str) -> bool:
    """Click a tab in the case details view and wait for its content to fully load."""
    try:
        # Map of tab names to their href patterns and content identifiers
        tab_info = {
            'advocates': {
                'href': '#w3-tab5',
                'content_selector': 'div.panel-title:contains("Advocate for")'
            },
            'parties': {
                'href': '#w3-tab3',
                'content_selector': 'table.kv-grid-table tbody tr'
            },
            'profile': {
                'href': '#w3-tab0',
                'content_selector': 'table.detail-view'
            }
        }
        
        if tab_name not in tab_info:
            return False
            
        # Find and click the tab
        tab_link = wait.until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, f"a[href*='{tab_info[tab_name]['href']}']"))
        )
        
        # Try multiple click methods
        try:
            tab_link.click()
        except:
            try:
                driver.execute_script("arguments[0].click();", tab_link)
            except:
                ActionChains(driver).move_to_element(tab_link).click().perform()
        
        # Wait for tab switch and loading
        time.sleep(1.5)
        
        # Wait for loading overlay to disappear if present
        overlays = driver.find_elements(By.CSS_SELECTOR, ".kv-loader-overlay")
        if overlays:
            wait.until(
                EC.invisibility_of_element_located((By.CSS_SELECTOR, ".kv-loader-overlay"))
            )
        
        # Wait for the active tab and its content
        wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, f"div{tab_info[tab_name]['href']}.active"))
        )
        
        content_wait = WebDriverWait(driver, 10)
        
        # Wait for tab-specific content
        if tab_name == 'advocates':
            content_wait.until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.panel-primary"))
            )
        elif tab_name == 'parties':
            content_wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "table.kv-grid-table"))
            )
        elif tab_name == 'profile':
            content_wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "table.detail-view tr"))
            )
        
        # Final small wait to ensure any animations are complete
        time.sleep(0.5)
        
        return True
        
    except Exception as e:
        print(f"[WARNING] Error clicking {tab_name} tab: {e}")
        return False

def extract_advocates(driver: webdriver.Chrome, wait: WebDriverWait) -> Dict:
    """Extract advocates information from the advocates tab."""
    advocates = {
        "applicant": [],
        "respondent": []
    }
    
    try:
        print("[DEBUG] Starting advocates extraction...")
        
        # Click the advocates tab first
        if not click_tab(driver, wait, "advocates"):
            print("[DEBUG] Failed to click advocates tab")
            advocates["applicant"] = ["NA"]
            advocates["respondent"] = ["NA"]
            return advocates
            
        # Wait for the parent container that holds both applicant and respondent sections
        try:
            wait.until(
                EC.presence_of_element_located((By.CLASS_NAME, "caseattach-index"))
            )
        except TimeoutException:
            print("[INFO] No advocates container found")
            advocates["applicant"] = ["NA"]
            advocates["respondent"] = ["NA"]
            return advocates
            
        print("[DEBUG] Looking for advocate panels...")
        # Look for both columns containing advocate panels
        panels = driver.find_elements(By.CSS_SELECTOR, "div.col-md-6 div.panel.panel-primary")
        if not panels:
            print("[INFO] No advocate panels found")
            advocates["applicant"] = ["NA"]
            advocates["respondent"] = ["NA"]
            return advocates
            
        # Process each panel
        for panel in panels:
            try:
                # Get the panel title to determine if it's applicant or respondent
                panel_heading = panel.find_element(By.CSS_SELECTOR, ".panel-heading")
                title_elem = panel_heading.find_element(By.CSS_SELECTOR, "h3.panel-title")
                title = title_elem.text.strip()
                print(f"[DEBUG] Processing panel: {title}")
                
                # Determine which list to use
                target_list = None
                if "Advocate for Applicant" in title:
                    target_list = advocates["applicant"]
                elif "Advocate for Respondent" in title:
                    target_list = advocates["respondent"]
                else:
                    continue
                    
                # Check for "No results found" message
                empty_cells = panel.find_elements(By.CSS_SELECTOR, "td[colspan='2'] div.empty")
                if empty_cells:
                    empty_text = empty_cells[0].text.strip()
                    if "No results found" in empty_text:
                        print(f"[DEBUG] No results found in {title}")
                        target_list.append("NA")
                        continue
        
                # Find the table in this panel
                table = panel.find_element(By.CSS_SELECTOR, "table.kv-grid-table")
                
                # First check if table has "No results found"
                empty_rows = table.find_elements(By.CSS_SELECTOR, "tr td[colspan='2'] div.empty")
                if empty_rows and "No results found" in empty_rows[0].text:
                    print(f"[DEBUG] No advocates found in {title}")
                    target_list.append("NA")
                    continue
                
                # Get all rows with class crud-datatable
                rows = table.find_elements(By.CSS_SELECTOR, "tr.crud-datatable")
                if not rows:
                    print(f"[DEBUG] No advocate rows found in {title}")
                    target_list.append("NA")
                    continue
                
                print(f"[DEBUG] Found {len(rows)} advocate rows")
                
                # Process each row
                for row in rows:
                    try:
                        # Get cells by their data-col-seq attribute
                        name_cell = row.find_element(By.CSS_SELECTOR, "td[data-col-seq='0']")
                        date_cell = row.find_element(By.CSS_SELECTOR, "td[data-col-seq='1']")
                        
                        name_text = name_cell.text.strip()
                        entry_date_text = date_cell.text.strip()
                        
                        # Convert date format from DD-MMM-YY to standard format
                        try:
                            if entry_date_text:
                                date_obj = datetime.strptime(entry_date_text, "%d-%b-%y")
                                entry_date = date_obj.strftime("%Y-%m-%d")
                            else:
                                entry_date = "NA"
                        except ValueError:
                            entry_date = entry_date_text
                        
                        # Extract name and ledger number
                        if "(" in name_text and ")" in name_text:
                            name, ledger = name_text.split("(", 1)
                            ledger = ledger.rstrip(")")
                        else:
                            name = name_text
                            ledger = "NA"
                            
                        target_list.append({
                            "name": name.strip(),
                            "ledger_no": ledger.strip(),
                            "entry_date": entry_date
                        })
                        print(f"[DEBUG] Added advocate: {name.strip()}")
                    except Exception as e:
                        print(f"[WARNING] Error processing advocate row: {e}")
                        continue
                        
            except Exception as e:
                print(f"[WARNING] Error processing panel {title}: {e}")
                continue
        
        # Check if we found any advocates
        if not advocates["applicant"] and not advocates["respondent"]:
            print("[INFO] No advocates found in tables")
            advocates["applicant"] = ["NA"]
            advocates["respondent"] = ["NA"]
        else:
            print(f"[INFO] Found {len(advocates['applicant'])} applicant and {len(advocates['respondent'])} respondent advocates")
                
    except Exception as e:
        print(f"[WARNING] Error in advocates extraction: {e}")
    
    return advocates

def extract_parties(driver: webdriver.Chrome, wait: WebDriverWait) -> List[Dict]:
    """Extract parties information from the parties tab."""
    parties = []
    
    try:
        # Click the parties tab first
        if not click_tab(driver, wait, "parties"):
            return parties
            
        # Wait for parties table to load
        wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ".panel-title"))
        )
        
        try:
            # Wait for the table containing parties
            parties_table = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "#crud-datatable-container table.kv-grid-table"))
            )
            
            # Extract parties from table
            rows = parties_table.find_elements(By.CSS_SELECTOR, "tr.crud-datatable")
            for row in rows:
                try:
                    party_no = row.find_element(By.CSS_SELECTOR, "td[data-col-seq='0']").text.strip()
                    party_name = row.find_element(By.CSS_SELECTOR, "td[data-col-seq='1']").text.strip()
                    
                    if party_no.isdigit() and party_name:
                        parties.append({
                            "party_no": int(party_no),
                            "name": party_name
                        })
                except Exception as e:
                    print(f"[WARNING] Error parsing party row: {e}")
                    continue
                    
        except Exception as e:
            print(f"[WARNING] Error finding parties table: {e}")
            
    except Exception as e:
        print(f"[WARNING] Error in parties extraction: {e}")
    
    return parties

def generate_tagline(case_data: Dict) -> str:
    """Generate a descriptive tagline for the case."""
    if case_data["matter"] != "NA":
        status = "pending" if case_data["status"] == "Pending" else "disposed"
        return f"{case_data['matter']} - {status}"
    return "NA"


def jump_to_page(driver: webdriver.Chrome, page_num: int) -> bool:
    """Debug helper: Jump directly to a specific page number."""
    try:
        # Find any pagination link with page parameter
        links = driver.find_elements(By.CSS_SELECTOR, ".pagination li a[data-page]")
        if not links:
            return False
            
        # Get the first link and modify its href to our target page
        link = links[0]
        href = link.get_attribute("href")
        new_href = href.replace(f"page={link.get_attribute('data-page')}", f"page={page_num}")
        
        # Use JavaScript to navigate to the new URL
        driver.execute_script(f"window.location.href = '{new_href}'")
        time.sleep(3)  # Wait for page load
        return True
    except Exception as e:
        print(f"[DEBUG] Error jumping to page {page_num}: {e}")
        return False

def scrape_karachi_subcourt(driver: webdriver.Chrome, wait: WebDriverWait, court_value: str, 
                     court_name: str, start_page: int = 1, checkpoint=None) -> List[Dict]:
    """Scrape cases for a specific Karachi sub-court with resume capability."""
    cases = []
    page = start_page
    batch_size = 5  # Increased batch size for better performance
    current_batch = []
    start_time = time.time()
    
    try:
        # Select court from dropdown
        dropdown = wait.until(
            EC.presence_of_element_located((By.ID, "casessearch-circuitcode"))
        )
        dropdown.find_element(By.CSS_SELECTOR, f"option[value='{court_value}']").click()
        print(f"[INFO] Selected {court_name}")
        
        # Click Search
        search_btn = wait.until(
            EC.element_to_be_clickable((By.ID, "submit_search"))
        )
        search_btn.click()
        print(f"[INFO] Searching {court_name} cases")
        
        total_pages = 1
        while True:  # Handle pagination
            try:
                # Wait for results table
                table = wait.until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "table tbody"))
                )
                
                # Check if we have any pagination
                pagination = driver.find_elements(By.CSS_SELECTOR, ".pagination")
                if pagination:
                    # Get all page numbers currently visible
                    page_numbers = driver.find_elements(By.CSS_SELECTOR, ".pagination li:not(.next):not(.prev) a")
                    if page_numbers:
                        # Get the highest page number currently visible
                        current_max_page = max(int(p.text) for p in page_numbers if p.text.isdigit())
                        if current_max_page > total_pages:
                            total_pages = current_max_page
                            print(f"[INFO] Updated total pages to {total_pages}")
                
                rows = table.find_elements(By.TAG_NAME, "tr")
                print(f"[INFO] {court_name} → Page {page}, {len(rows)} rows found")
                
                # Process each case on current page
                total_rows = len(rows)
                for idx in range(total_rows):  # Use index instead of iterating over stale elements
                    try:
                        # Calculate and display progress
                        cases_per_page = 20  # Standard number of cases per page
                        estimated_total = total_pages * cases_per_page
                        current_case = ((page - 1) * cases_per_page) + idx + 1
                        elapsed_time = time.time() - start_time
                        cases_per_second = current_case / elapsed_time if elapsed_time > 0 else 0
                        estimated_remaining = (estimated_total - current_case) / cases_per_second if cases_per_second > 0 else 0
                        
                        print(f"\r[PROGRESS] {court_name}: {current_case}/{estimated_total} "
                              f"({(current_case/estimated_total*100):.1f}%) "
                              f"Cases/sec: {cases_per_second:.2f} "
                              f"Est. remaining: {estimated_remaining/60:.1f}min", end="")
                        
                        # Re-fetch the current row to avoid stale element
                        current_row = wait.until(
                            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "table tbody tr"))
                        )[idx]
                        
                        case = CaseData(len(cases) + 1, court_name)
                        cols = current_row.find_elements(By.TAG_NAME, "td")
                        
                        # Extract basic case info from table
                        basic_info = [col.text.strip() for col in cols]
                        case.data.update({
                            "case_name": basic_info[1] if len(basic_info) > 1 else "NA",
                            "case_no": int(basic_info[2]) if len(basic_info) > 2 and basic_info[2].isdigit() else 0,
                            "case_year": int(basic_info[3]) if len(basic_info) > 3 and basic_info[3].isdigit() else 0,
                            "case_title": basic_info[6] if len(basic_info) > 6 else "NA",
                            "matter": basic_info[7] if len(basic_info) > 7 else "NA"
                        })
                        
                        # Find and click View button for this specific row
                        view_btn = wait.until(
                            EC.element_to_be_clickable((By.CSS_SELECTOR, f"table tbody tr:nth-child({idx + 1}) td:last-child a.btn.btn-primary"))
                        )
                        driver.execute_script("arguments[0].click();", view_btn)
                        
                        # Wait for the detail view page to load completely
                        wait.until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, "table.detail-view"))
                        )
                        
                        # Wait for data tables to load
                        wait.until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, "table.detail-view"))
                        )
                        time.sleep(2)
                        
                        # Extract all case data
                        profile_data = extract_case_profile(driver, wait)
                        case.data["details"]["profile"].update(profile_data)
                        
                        # Update case status and dates
                        case.data["status"] = "Disposed" if profile_data["disposal_date"] != "NA" else "Pending"
                        case.data["disposal_date"] = profile_data["disposal_date"]
                        case.data["institution_date"] = profile_data["institution_date"]
                        
                        # Get advocates data
                        advocates_data = extract_advocates(driver, wait)
                        
                        # Update advocates data with proper handling of empty cases
                        if isinstance(advocates_data["applicant"], list) and isinstance(advocates_data["respondent"], list):
                            if advocates_data["applicant"] == ["NA"] and advocates_data["respondent"] == ["NA"]:
                                # Both sections are empty
                                case.data["details"]["advocates"]["applicant"] = []
                                case.data["details"]["advocates"]["respondent"] = []
                            else:
                                # At least one section has advocates
                                case.data["details"]["advocates"]["applicant"] = (
                                    [] if advocates_data["applicant"] == ["NA"] else advocates_data["applicant"]
                                )
                                case.data["details"]["advocates"]["respondent"] = (
                                    [] if advocates_data["respondent"] == ["NA"] else advocates_data["respondent"]
                                )
                        
                        # Get parties data
                        parties_data = extract_parties(driver, wait)
                        case.data["details"]["parties"].extend(parties_data)
                        
                        print(f"[INFO] Successfully extracted all details for case {case.data['sr_no']}")
                        
                        # Generate tagline
                        case.data["tagline"] = generate_tagline(case.data)
                        
                        # Store the current URL before going back
                        detail_url = driver.current_url
                        
                        # Go back to results page
                        driver.execute_script("window.history.go(-1)")
                        
                        # Wait for URL to change (confirms navigation completed)
                        wait.until(lambda driver: driver.current_url != detail_url)
                        
                        # Wait for results table to be present and visible
                        table = wait.until(
                            EC.visibility_of_element_located((By.CSS_SELECTOR, "table tbody"))
                        )
                        
                        # Wait a moment for any animations/transitions
                        time.sleep(1)
                        
                        # Re-fetch all rows to get fresh references
                        rows = wait.until(
                            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "table tbody tr"))
                        )
                        
                    except Exception as e:
                        print(f"\n[WARNING] Error processing case {len(cases) + 1}: {e}")
                        # Try to recover by going back to results page
                        for recovery_attempt in range(3):  # Try recovery up to 3 times
                            try:
                                # First try normal navigation back
                                driver.execute_script("window.history.go(-1)")
                                
                                # Wait for results table with increasing timeouts
                                wait_recovery = WebDriverWait(driver, 10 * (recovery_attempt + 1))
                                wait_recovery.until(
                                    EC.visibility_of_element_located((By.CSS_SELECTOR, "table tbody"))
                                )
                                
                                # Re-fetch rows after recovery
                                rows = wait.until(
                                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, "table tbody tr"))
                                )
                                
                                print(f"[INFO] Successfully recovered on attempt {recovery_attempt + 1}")
                                break
                                
                            except Exception as recovery_error:
                                print(f"[WARNING] Recovery attempt {recovery_attempt + 1} failed: {recovery_error}")
                                if recovery_attempt == 2:  # Last attempt
                                    print("[ERROR] Failed all recovery attempts, saving progress and continuing...")
                                    # Save current batch before moving to next court
                                    if current_batch:
                                        save_court_data("Karachi", current_batch)
                                        current_batch = []
                                    # Update checkpoint if provided
                                    if checkpoint:
                                        checkpoint.save_checkpoint(court_name, page, len(cases))
                                    return cases  # Return what we have so far
                    
                    # Add the case to our lists and save if needed
                    if case.data:  # Only add if we have data
                        cases.append(case.data)
                        current_batch.append(case.data)
                        
                        # Save batch if it reaches the threshold
                        if len(current_batch) >= batch_size:
                            save_court_data("Karachi", current_batch)
                            current_batch = []
                            print(f"[INFO] Saved batch - Total cases so far: {len(cases)}")
                            
                            # Update checkpoint if provided
                            if checkpoint:
                                checkpoint.save_checkpoint(court_name, page, len(cases))
                    
                    # Only add case once to avoid duplication
                    if case.data not in cases:
                        cases.append(case.data)
                    print(f"[INFO] Processed case {len(cases)} from {court_name}")
                
                # Try to go to next page
                # First check if next button is disabled
                next_li = driver.find_elements(By.CSS_SELECTOR, "li.next")
                if not next_li or "disabled" in next_li[0].get_attribute("class"):
                    print(f"[INFO] Reached last page for {court_name} (Next button is disabled)")
                    print(f"[INFO] Completed all pages for {court_name}")
                    print("[INFO] Moving to next court...")
                    break

                # Get the next button if it's not disabled
                next_btn = next_li[0].find_elements(By.TAG_NAME, "a")
                if not next_btn:
                    print(f"[INFO] No more pages available for {court_name} (Next link not found)")
                    break
                
                # Click next page button
                try:
                    driver.execute_script("arguments[0].click();", next_btn[0])
                    page += 1
                    time.sleep(3)  # Wait for next page to load
                    
                    # After clicking next, wait for the page to load and check for new pagination
                    try:
                        wait.until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, ".pagination"))
                        )
                        time.sleep(1)  # Small wait for animation
                    except TimeoutException:
                        pass  # If no pagination found, continue with current page
                    
                    # Wait for table to refresh
                    wait.until(
                        EC.staleness_of(table)
                    )
                except Exception as e:
                    print(f"[WARNING] Error navigating to next page: {e}")
                    break
                
            except (NoSuchElementException, TimeoutException) as e:
                print(f"[WARNING] Error on page {page}: {e}")
                break
                
    except Exception as e:
        print(f"[ERROR] Could not scrape {court_name}: {e}")
        
    finally:
        # Save any remaining cases in the batch
        if current_batch:
            save_court_data("Karachi", current_batch)
            print(f"[INFO] Saved final batch for {court_name} - Total cases: {len(cases)}")
    
    return cases

def save_court_data(court_name: str, cases: List[Dict], is_initial: bool = False, append_single: bool = False):
    """Save court cases to JSON file with proper metadata.
    
    Args:
        court_name: Name of the court
        cases: List of cases to save
        is_initial: If True, initializes file if it doesn't exist
        append_single: If True, assumes cases contains a single case to append
    """
    output_file = f"SindhCourt_{court_name}.json"
    mode = "r+" if not is_initial and not append_single else "w"
    
    try:
        # Try to read existing data first
        with open(output_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        if is_initial:
            # If file exists and is_initial is True, keep existing data
            print(f"[INFO] Found existing data file with {len(data['cases'])} cases")
        else:
            # Append new cases to existing data
            data["cases"].extend(cases)
            
    except FileNotFoundError:
        # File doesn't exist, create new
        data = {
            "metadata": METADATA.copy(),
            "cases": cases
        }
        data["metadata"]["file_name"] = output_file
        if is_initial:
            print("[INFO] Creating new data file")
    
    # Update last modified timestamp
    data["metadata"]["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    data["metadata"]["total_cases"] = len(data["cases"])
    
    with open(output_file, mode, encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"[SAVE] Updated {output_file} - Total cases: {len(data['cases'])}")


def scrape_karachi_courts() -> List[Dict]:
    """Scrape all cases from Karachi courts using full parallelization."""
    print("[START] Beginning fully parallel scraping of Karachi High Court cases...")
    all_cases = []
    
    try:
        # Initialize/load results file
        save_court_data("Karachi", [], is_initial=True)
        
        # Get list of court options
        court_options = list(COURT_OPTIONS.items())
        total_courts = len(court_options)
        
        print(f"\n[STRATEGY] Total courts to process: {total_courts}")
        print(f"[STRATEGY] Using full parallelization for all courts")
        
        # Process all courts in parallel from the start
        from parallel_scraper import scrape_courts_parallel
        
        # Convert court options to dictionary for parallel processing
        courts_dict = dict(court_options)
        print(f"\n[PARALLEL] Starting parallel processing for all {len(courts_dict)} courts")
        parallel_cases = scrape_courts_parallel(courts_dict)
        if parallel_cases:
            all_cases.extend(parallel_cases)
            print(f"[INFO] Total cases collected: {len(all_cases)}")
            
    except Exception as e:
        print(f"[ERROR] Failed to scrape Karachi courts: {e}")
        if all_cases:  # Save any cases we managed to get
            save_court_data("Karachi", all_cases)
            
    return all_cases

def main():
    """Main function to scrape Karachi courts."""
    cases = scrape_karachi_courts()
    # Final save not needed as we save incrementally
    print(f"\n[COMPLETE] Finished scraping Karachi courts - Total cases: {len(cases)}")

if __name__ == "__main__":
    main()

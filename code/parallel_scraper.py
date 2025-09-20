"""Parallel scraping coordinator using ProcessPoolExecutor."""
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, List, Optional
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

def get_optimized_chrome_options(headless: bool = True) -> Options:
    """Get optimized Chrome options for faster scraping."""
    options = webdriver.ChromeOptions()
    
    if headless:
        options.add_argument("--headless=new")
    
    # Performance optimizations
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--remote-debugging-port=0")
    options.add_argument("--disable-software-rasterizer")
    options.add_argument("--disable-notifications")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-dev-tools")
    options.add_argument("--disable-logging")
    
    # Disable images for faster loading
    prefs = {
        "profile.managed_default_content_settings.images": 2,
        "profile.default_content_settings.popups": 0,
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True
    }
    options.add_experimental_option("prefs", prefs)
    
    return options

def scrape_court_parallel(court_value: str, court_name: str, checkpoint_file: str) -> List[Dict]:
    """Worker function to scrape a single court in parallel."""
    from scraper import get_driver, scrape_karachi_subcourt, save_court_data, KARACHI_URL
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from checkpoint_manager import CheckpointManager
    import traceback
    import time
    
    # Initialize checkpoint manager for this court
    checkpoint = CheckpointManager(checkpoint_file)
    
    # Check if court is already completed
    if checkpoint.is_court_completed(court_name):
        print(f"[INFO] Skipping completed court: {court_name}")
        return []
    
    # Get resume point if any
    current_court, start_page = checkpoint.get_resume_point()
    if current_court != court_name:
        start_page = 1
    
    # Initialize variables
    driver = None
    cases = []
    max_retries = 3
    
    for retry in range(max_retries):
        try:
            # Initialize Chrome with optimized options
            driver = get_driver(headless=True)
            wait = WebDriverWait(driver, 10)  # Slightly increased wait time
            
            # Navigate to the main page
            driver.get(KARACHI_URL)
            
            # Wait for dropdown to be present
            wait.until(EC.presence_of_element_located((By.ID, "casessearch-circuitcode")))
            print(f"[INFO] Successfully initialized browser for {court_name} (Attempt {retry + 1})")
            
            # If we got here, initialization was successful
            break
            
        except Exception as e:
            print(f"[WARNING] Failed to initialize browser for {court_name} (Attempt {retry + 1}): {e}")
            if driver:
                try:
                    driver.quit()
                except:
                    pass
            if retry == max_retries - 1:  # Last attempt
                print(f"[ERROR] Failed to initialize browser for {court_name} after {max_retries} attempts")
                return cases
            time.sleep(5)  # Wait before retrying
    
    try:
        # Scrape court with resume capability
        cases = scrape_karachi_subcourt(
            driver, wait, court_value, court_name, 
            start_page=start_page,
            checkpoint=checkpoint
        )
        
        # Mark court as complete
        checkpoint.mark_court_complete(court_name)
        return cases
        
    finally:
        driver.quit()

def scrape_courts_parallel(courts_to_scrape: Dict[str, str], max_workers: Optional[int] = None) -> List[Dict]:
    """
    Scrape multiple courts in parallel using ProcessPoolExecutor.
    
    Args:
        courts_to_scrape: Dict mapping court_value to court_name
        max_workers: Maximum number of parallel processes (defaults to CPU count)
    """
    if max_workers is None:
        cpu_count = os.cpu_count() or 4
        # Use more workers but still leave some CPU headroom
        max_workers = min(len(courts_to_scrape), max(cpu_count - 1, 2))
        
    print(f"\n[PARALLEL] Starting parallel scraping with {max_workers} workers")
    print(f"[PARALLEL] Courts to process: {', '.join(courts_to_scrape.values())}")
    print(f"[PARALLEL] CPU cores available: {os.cpu_count()}")
    print(f"[PARALLEL] Workers per core ratio: {max_workers/os.cpu_count():.2f}")
        
    checkpoint_file = "scraping_checkpoint.json"
    all_cases = []
    
    print(f"[INFO] Starting parallel scraping with {max_workers} workers")
    
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # Submit all scraping jobs
        future_to_court = {
            executor.submit(scrape_court_parallel, court_value, court_name, checkpoint_file): 
            (court_value, court_name)
            for court_value, court_name in courts_to_scrape.items()
        }
        
        # Process completed courts as they finish
        for future in as_completed(future_to_court):
            court_value, court_name = future_to_court[future]
            try:
                cases = future.result()
                if cases:
                    all_cases.extend(cases)
                    print(f"[SUCCESS] Completed {court_name} - Got {len(cases)} cases")
            except Exception as e:
                print(f"[ERROR] Failed to scrape {court_name}: {e}")
                
    return all_cases
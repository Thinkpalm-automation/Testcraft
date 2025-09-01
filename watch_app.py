import time
import subprocess
import sys
import logging
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import os
import signal

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class AppEventHandler(FileSystemEventHandler):
    def __init__(self):
        self.process = None
        self.last_reload = 0
        self.reload_delay = 1  # Minimum seconds between reloads

    def on_modified(self, event):
        if event.src_path.endswith(('.py', '.yaml')):
            current_time = time.time()
            if current_time - self.last_reload < self.reload_delay:
                return
            
            self.last_reload = current_time
            self.reload_app()

    def reload_app(self):
        """Reload the Streamlit app by sending SIGUSR1 signal"""
        try:
            logger.info("Reloading application...")
            
            if self.process:
                # Send SIGUSR1 signal to trigger Streamlit rerun
                os.kill(self.process.pid, signal.SIGUSR1)
                logger.info("Sent reload signal to Streamlit")
            else:
                # Start new process if none exists
                self.start_process()
                
        except Exception as e:
            logger.error(f"Error reloading application: {e}")

    def start_process(self):
        """Start the Streamlit process"""
        try:
            env = {
                **os.environ,
                'PYTHONPATH': os.getcwd(),
                'STREAMLIT_SERVER_LOG_LEVEL': 'info',
                'STREAMLIT_BROWSER_GATHER_USAGE_STATS': 'false'
            }
            
            self.process = subprocess.Popen(
                [sys.executable, "-m", "streamlit", "run", "app.py"],
                env=env
            )
            logger.info("Started Streamlit process")
        except Exception as e:
            logger.error(f"Error starting process: {e}")

def main():
    # Create event handler and observer
    event_handler = AppEventHandler()
    observer = Observer()
    observer.schedule(event_handler, path='.', recursive=False)
    observer.start()
    
    try:
        # Start initial process
        event_handler.start_process()
        
        # Keep the script running
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopping application watcher")
        if event_handler.process:
            event_handler.process.terminate()
        observer.stop()
    observer.join()

if __name__ == "__main__":
    main() 
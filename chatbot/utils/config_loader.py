import yaml
import logging
import os

logger = logging.getLogger(__name__)

def load_config():
    """Load configuration from YAML file"""
    config_path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "config",
        "config.yaml"
    )
    
    try:
        with open(config_path, 'r') as file:
            config = yaml.safe_load(file)
            
        if not config:
            raise ValueError("Empty configuration file")
            
        logger.info("Configuration loaded successfully")
        return config
        
    except Exception as e:
        logger.error(f"Error loading configuration: {str(e)}")
        raise 
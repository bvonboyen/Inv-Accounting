# src/asset_pipeline/config.py

"""
See LICENSE file at the root of this repository for details on the MIT License.
"""

import yaml
from pathlib import Path

def load_config(config_path=None):
    """
    Load configuration settings from a default location or environment variables.
    
    Returns:
        dict: Configuration dictionary containing various settings.
    """
    if not config_path:
        # Get the directory of the current script
        script_dir = Path(__file__).resolve().parent
        # Construct the path to the config.yaml file in the same directory as the script
        config_path = script_dir / "config.yaml"

    with open(config_path, 'r') as f:
        cfg = yaml.safe_load(f)

    print(f"Loaded configurations are: {cfg}")
    
    return cfg
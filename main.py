#!/usr/bin/env python3
"""
MyWhoosh to Garmin Connect Activity Sync

Fetches activities from MyWhoosh, modifies the device type to Garmin Edge 840,
and uploads them to Garmin Connect with automatic duplicate detection.

Usage:
    python main.py                  # Sync the latest activity
    python main.py --batch 10       # Sync last 10 activities
    python main.py --file ride.fit  # Only convert a FIT file downloaded by hand
"""

import os
import sys
import logging
import warnings
import argparse
from datetime import datetime
from typing import Optional
from getpass import GetPassWarning, getpass
from dotenv import load_dotenv

# Suppress urllib3 LibreSSL warning on macOS
warnings.filterwarnings('ignore', message='urllib3 v2 only supports OpenSSL 1.1.1+')

from services.mywhoosh_service import MyWhooshService
from services.fit_file_service import FitFileService
from services.garmin_service import GarminService
from services.activity_processor import ActivityProcessor


def setup_logging(log_level: str = 'INFO') -> None:
    """Configure logging for the application.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR)
    """
    log_format = (
        '%(asctime)s - %(levelname)s - %(name)s - %(message)s'
    )
    
    # Get root logger and configure it
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    
    # Remove any existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Create formatter
    formatter = logging.Formatter(log_format)
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # File handler
    file_handler = logging.FileHandler('mywhoosh_to_garmin.log')
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)


def prompt_secret(label: str) -> str:
    """Read a secret without echoing it to the terminal."""
    if not sys.stdin.isatty():
        raise ValueError(f"{label} requires an interactive terminal.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', GetPassWarning)
            value = getpass(f"{label}: ")
    except (EOFError, GetPassWarning) as e:
        raise ValueError(f"Could not securely read {label}.") from e
    if not value:
        raise ValueError(f"{label} cannot be empty.")
    return value


def load_config() -> dict:
    """Load configuration, prompting for missing passwords in a terminal.
    
    Returns:
        Dictionary with configuration values
        
    Raises:
        ValueError: If required configuration is missing
    """
    load_dotenv()
    
    config = {
        'mywhoosh_email': os.getenv('MYWHOOSH_EMAIL'),
        'mywhoosh_password': os.getenv('MYWHOOSH_PASSWORD'),
        'garmin_username': os.getenv('GARMIN_USERNAME'),
        'garmin_password': os.getenv('GARMIN_PASSWORD'),
        'log_level': os.getenv('LOG_LEVEL', 'INFO'),
    }
    
    if config['mywhoosh_email'] and config['garmin_username'] and sys.stdin.isatty():
        if not config['mywhoosh_password']:
            config['mywhoosh_password'] = prompt_secret("MyWhoosh password")
        if not config['garmin_password']:
            config['garmin_password'] = prompt_secret("Garmin Connect password")

    required_keys = [
        'mywhoosh_email',
        'mywhoosh_password',
        'garmin_username',
        'garmin_password'
    ]
    
    missing = [k for k in required_keys if not config[k]]
    
    if missing:
        missing_vars = [k.upper() for k in missing]
        raise ValueError(
            f"Missing required configuration: {', '.join(missing_vars)}\n"
            f"Please check your .env file. See .env.example for reference."
        )
    
    return config


def default_output_path(input_path: str) -> str:
    """Return the path for the converted copy, next to the original file."""
    stem, _ = os.path.splitext(input_path)
    return f"{stem}_edge840.fit"


def convert_local_file(input_path: str, output_path: Optional[str] = None) -> int:
    """Rewrite a manually downloaded FIT file as a Garmin Edge 840 activity.

    Needs no MyWhoosh or Garmin login. The original file is left untouched.

    Returns:
        Exit code (0=success, 1=conversion failed, 2=invalid paths)
    """
    load_dotenv()
    setup_logging(os.getenv('LOG_LEVEL', 'INFO'))
    logger = logging.getLogger(__name__)

    input_path = os.path.expanduser(input_path)
    output_path = os.path.expanduser(output_path) if output_path else default_output_path(input_path)

    if not os.path.isfile(input_path):
        logger.error(f"FIT file not found: {input_path}")
        return 2
    if os.path.abspath(output_path) == os.path.abspath(input_path):
        logger.error("Output path must differ from the input file; the original is kept as is.")
        return 2

    try:
        FitFileService().modify_device_info(input_path, output_path=output_path)
    except RuntimeError as e:
        logger.error(str(e))
        return 1

    logger.info(f"Saved converted file: {output_path}")
    logger.info("Import it in Garmin Connect to add it as a Garmin Edge 840 activity.")
    return 0


def main() -> int:
    """Main entry point.
    
    Returns:
        Exit code (0=success, 1=failure, 2=config error)
    """
    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='Sync cycling activities from MyWhoosh to Garmin Connect'
    )
    parser.add_argument(
        '--batch',
        type=int,
        metavar='COUNT',
        help='Sync multiple activities (e.g., --batch 10). Omit to sync only latest.'
    )
    parser.add_argument(
        '--no-duplicates',
        action='store_true',
        help='Skip duplicate checking (faster but may upload duplicates)'
    )
    parser.add_argument(
        '--file',
        metavar='FIT_FILE',
        help='Only convert a FIT file you downloaded from MyWhoosh yourself. '
             'No logins; the result is saved as <name>_edge840.fit next to it.'
    )
    parser.add_argument(
        '--output',
        metavar='PATH',
        help='With --file: where to save the converted file'
    )
    args = parser.parse_args()

    if args.output and not args.file:
        parser.error('--output can only be used with --file')
    if args.file:
        if args.batch or args.no_duplicates:
            parser.error('--file cannot be combined with --batch or --no-duplicates')
        return convert_local_file(args.file, args.output)
    
    try:
        # Load configuration
        config = load_config()
        
        # Setup logging
        setup_logging(config['log_level'])
        logger = logging.getLogger(__name__)
        
        # Application header
        logger.info("=" * 80)
        logger.info("MyWhoosh to Garmin Connect Activity Sync")
        logger.info("=" * 80)
        logger.info(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info("")
        
        # Initialize services
        logger.info("Initializing services...")
        
        mywhoosh_service = MyWhooshService(
            config['mywhoosh_email'],
            config['mywhoosh_password']
        )
        
        fit_file_service = FitFileService()
        
        garmin_service = GarminService(
            config['garmin_username'],
            config['garmin_password'],
            prompt_mfa=lambda: prompt_secret("Garmin Connect verification code"),
        )
        
        logger.info("Services initialized")
        logger.info("")
        
        # Create processor and run
        processor = ActivityProcessor(
            mywhoosh_service,
            fit_file_service,
            garmin_service
        )
        
        check_duplicates = not args.no_duplicates
        
        # Choose sync mode
        if args.batch:
            # Batch mode: sync multiple activities
            stats = processor.process_multiple_activities(
                limit=args.batch,
                check_duplicates=check_duplicates
            )
            success = stats['errors'] == 0 and (stats['synced'] > 0 or stats['skipped'] > 0)
        else:
            # Single activity mode: sync latest
            success = processor.process_latest_activity(check_duplicates=check_duplicates)
        
        # Footer
        logger.info("")
        logger.info(f"Finished at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        if success:
            logger.info("Exiting with success")
            return 0
        else:
            logger.error("Exiting with failure")
            return 1
    
    except ValueError as e:
        # Configuration error
        print(f"\n❌ Configuration Error: {e}\n", file=sys.stderr)
        return 2
    
    except KeyboardInterrupt:
        print("\n\n⚠ Interrupted by user\n", file=sys.stderr)
        return 130
    
    except Exception as e:
        # Setup basic logging if it failed earlier
        if not logging.getLogger().hasHandlers():
            logging.basicConfig(level=logging.ERROR)
        
        logging.exception(f"Unexpected error: {e}")
        print(f"\n❌ Unexpected error: {e}\n", file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())

import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from modules import notifier

# Should deliver a message to your Telegram
notifier.send_message("🧪 *Test Message*\nNotifier is working correctly.")
notifier.notify_deadline_approaching("Prepare conference demo", 18.5)
notifier.notify_daily_summary(active=2, completed=5, failed=1)
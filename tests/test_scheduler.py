from unittest.mock import Mock
from flask import Flask

# Import your start_scheduler from your app file
from app import start_scheduler
from matching import generate_matches_pairs, generate_matches_groups


def test_start_scheduler_adds_friday_job(monkeypatch):
    """Ensure start_scheduler registers a Friday cron job and starts the scheduler."""
    
    # Create a fake scheduler mock
    fake_scheduler = Mock()
    # Mock get_job to return None (no existing job)
    fake_scheduler.get_job.return_value = None
    
    # Patch the BackgroundScheduler constructor to return our fake one
    monkeypatch.setattr("app.BackgroundScheduler", Mock(return_value=fake_scheduler))
    
    # Create a fake Flask app object
    app = Flask(__name__)
    
    # Call the scheduler function
    start_scheduler(app)
    
    # Verify scheduler.add_job() was called 3 times (pair matching + group matching + daily cleanup)
    assert fake_scheduler.add_job.call_count == 3
    
    # Get all calls to add_job
    calls = fake_scheduler.add_job.call_args_list
    
    # Find the pair matching job call
    pair_job_call = None
    group_job_call = None
    for call in calls:
        args, kwargs = call
        if kwargs.get("id") == "weekly_pair_matches":
            pair_job_call = call
        elif kwargs.get("id") == "weekly_group_matches":
            group_job_call = call
    
    # Verify the pair matching job was added
    assert pair_job_call is not None
    args, kwargs = pair_job_call
    
    # Verify the function and trigger are passed as positional arguments
    assert args[0] == generate_matches_pairs  # First arg should be the function
    assert args[1] == "cron"  # Second arg should be the trigger
    
    # Verify it's scheduled for Fridays at midnight
    assert kwargs["day_of_week"] == "fri"
    assert kwargs["hour"] == 0
    assert kwargs["minute"] == 0
    assert kwargs["id"] == "weekly_pair_matches"
    
    # Verify the group matching job was added
    assert group_job_call is not None
    args, kwargs = group_job_call
    
    # Verify it's scheduled for Tuesdays at midnight
    assert kwargs["day_of_week"] == "tue"
    assert kwargs["hour"] == 0
    assert kwargs["minute"] == 0
    assert kwargs["id"] == "weekly_group_matches"
    
    # Verify scheduler.start() was called
    fake_scheduler.start.assert_called_once()

    # Ensure the scheduler is stored on the Flask app for cleanup
    assert hasattr(app, "_scheduler")
    assert app._scheduler_started is True
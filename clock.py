# Compatibility only: the actual clock lives in app.clock.
from app.clock import (
    real_now, now, advance_time, reset_time,
    advance_demo_time, reset_demo_time, format_timestamp,
)

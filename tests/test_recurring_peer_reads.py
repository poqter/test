from datetime import date, timedelta
from unittest.mock import Mock

import pytest
from modules.activity.calendar_service import recurring_overlap


@pytest.mark.parametrize("count,reads", [(1, 1), (12, 2), (52, 6)])
def test_weekly_peer_reads_exclude_off_dates(count, reads):
    days = [str(date(2026, 1, 1) + timedelta(weeks=i)) for i in range(count)]
    rows = [dict(id=str(i), day=day, companion="peer", start_time="09:00",
                 end_time="10:00", status="예정") for i, day in enumerate(days)]
    db = Mock(uid="owner")
    db.period.return_value = []
    candidates = [dict(rows[-1], id="conflict"), dict(rows[0], day="2026-01-02", id="off")]
    def busy(method, path, body):
        assert method == "POST" and path == "rpc/sales_companion_busy_times"
        assert body["p_member"] == "peer"
        return [r for r in candidates if body["first_day"] <= r["day"] <= body["last_day"]]
    db.request.side_effect = busy
    updates = {r["id"]: {"data": {}} for r in rows[1:]}
    assert recurring_overlap(db, rows[0], {}, rows[1:], updates) == ["conflict"]
    assert db.request.call_count == reads
    db.period.assert_called_once()

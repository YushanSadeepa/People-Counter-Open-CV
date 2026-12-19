from app.schemas.job import LineConfig
from app.services.crossing_engine import CrossingEngine, MultiLineCounter


def make_engine(in_side="positive"):
    line = LineConfig(
        id="door_1", name="Door 1", x1=0, y1=100, x2=200, y2=100, in_side=in_side, margin_px=10
    )
    return CrossingEngine(line=line, cooldown_frames=10)


def test_completed_in_and_out():
    engine = make_engine("positive")
    assert engine.update(1, 100, 70, 0, 25.0) is None
    ev_in = engine.update(1, 100, 130, 15, 25.0)
    assert ev_in is not None and ev_in.direction == "IN"
    assert engine.in_count == 1 and engine.out_count == 0

    ev_out = engine.update(1, 100, 70, 30, 25.0)
    assert ev_out is not None and ev_out.direction == "OUT"
    assert engine.in_count == 1 and engine.out_count == 1


def test_turn_back_not_counted():
    engine = make_engine("positive")
    assert engine.update(2, 100, 70, 0, 25.0) is None
    assert engine.update(2, 100, 98, 5, 25.0) is None
    assert engine.update(2, 100, 75, 10, 25.0) is None
    assert engine.in_count == 0 and engine.out_count == 0


def test_stationary_jitter_not_counted():
    engine = make_engine("positive")
    for frame_idx, y in enumerate([95, 105, 98, 102, 99, 104]):
        assert engine.update(3, 100, y, frame_idx, 25.0) is None
    assert engine.in_count == 0 and engine.out_count == 0


def test_multi_line_tuple_normalization():
    counter = MultiLineCounter(
        lines=[
            (0, 100, 200, 100, "positive", 10),
            LineConfig(id="door_2", name="Door 2", x1=0, y1=300, x2=200, y2=300, in_side="negative", margin_px=10),
        ],
        cooldown_frames=5,
    )
    counter.update(1, 100, 70, 0, 25.0)
    evs1 = counter.update(1, 100, 130, 10, 25.0)
    assert any(e.direction == "IN" and e.line_id == "door_1" for e in evs1)

    counter.update(2, 100, 330, 0, 25.0)
    evs2 = counter.update(2, 100, 270, 10, 25.0)
    assert any(e.direction == "IN" and e.line_id == "door_2" for e in evs2)
    assert counter.in_count == 2
"""The market blend leaves a probability alone when the model weight is zero."""

from outputs.benter import benter_probability


def test_zero_model_weight_returns_the_market():
    assert benter_probability(0.70, 0.52, 0.0, 1.0) == 0.52


def test_equal_weights_sit_between_the_two_forecasts():
    blended = benter_probability(0.70, 0.40, 1.0, 1.0)
    assert 0.40 < blended < 0.70

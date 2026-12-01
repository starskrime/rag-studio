from app.api.elements import bbox_frac

PAGE = {"page_number": 1, "width_pts": 600.0, "height_pts": 800.0, "rotation": 0}


def test_bbox_frac_divides_points_by_unrotated_page_size():
    """Fractions are x/width_pts and y/height_pts of the unrotated page."""
    assert bbox_frac([60, 80, 300, 400], PAGE) == [0.1, 0.1, 0.5, 0.5]


def test_bbox_frac_is_none_for_rotated_page_or_missing_box():
    """No fraction is invented for a rotated page, a missing box or a missing page."""
    assert bbox_frac([0, 0, 1, 1], {**PAGE, "rotation": 90}) is None
    assert bbox_frac(None, PAGE) is None
    assert bbox_frac([0, 0, 1, 1], None) is None

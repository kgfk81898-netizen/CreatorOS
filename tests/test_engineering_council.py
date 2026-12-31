from creatoros.engineering_council import (
    CouncilDiscipline,
    REVIEW_SURFACES,
    SPECIALISTS,
    ReviewFinding,
    get_specialists_for,
    validate_review_findings,
)


def test_specialist_profiles_have_unique_keys_and_clear_mandates():
    keys = [profile.key for profile in SPECIALISTS]
    assert len(keys) == len(set(keys))
    assert len(SPECIALISTS) >= 20
    assert all(profile.mandate.strip() for profile in SPECIALISTS)
    assert all(profile.review_lenses for profile in SPECIALISTS)


def test_council_covers_independent_review_disciplines():
    disciplines = {profile.discipline for profile in SPECIALISTS}
    assert disciplines == set(CouncilDiscipline)
    assert len(REVIEW_SURFACES) >= 10
    assert get_specialists_for(CouncilDiscipline.SECURITY)


def test_review_finding_requires_evidence_impact_and_action():
    finding = ReviewFinding(
        reviewer_key="security_engineer",
        surface="authentication_authorization_validation_and_error_handling",
        severity="high",
        evidence="The route accepts an unvalidated owner_id.",
        impact="A caller may access another user's resource.",
        recommendation="Enforce ownership authorization and add a negative test.",
    )
    assert validate_review_findings((finding,)) == ()


def test_review_finding_rejects_unverifiable_or_unknown_findings():
    finding = ReviewFinding(
        reviewer_key="imaginary_reviewer",
        surface="everything_is_fine",
        severity="urgent",
        evidence=" ",
        impact=" ",
        recommendation=" ",
    )
    errors = validate_review_findings((finding,))
    assert len(errors) == 6

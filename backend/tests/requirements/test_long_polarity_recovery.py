from copy import deepcopy
import pytest
from app.engines.requirements.engine import _analyze_with_provider
from app.core.errors import AppError

def item(text, kind='deliverable'):
    return dict(text=text, evidence=text, category='functionality', kind=kind, reason='Explicit source')

async def run(source, raw):
    class Provider:
        async def extract_json(self, *args, **kwargs):
            return deepcopy(raw)
    return await _analyze_with_provider(source, Provider())

@pytest.mark.asyncio
@pytest.mark.parametrize('feature', ['SMS notifications', 'ERP integration', 'GIS integration', 'document-verification service'])
@pytest.mark.parametrize('qualifier', ['is under consideration', 'is preferred but not finalized', 'may be added if funding permits'])
async def test_long_optional_recovery(feature, qualifier):
    sentence = f'{feature} {qualifier}.'
    source = 'Show application status. ' * 50 + sentence
    raw = dict(confirmed=[item('Show application status.'), item(sentence)], unclear=[], missing=[])
    before = deepcopy(raw)
    result = await run(source, raw)
    assert raw == before
    assert any(r.evidence == sentence for r in result.requirements.unclear)
    assert any(r.text == 'Show application status.' for r in result.requirements.confirmed)

@pytest.mark.asyncio
@pytest.mark.parametrize('long', [False, True])
async def test_excluded_fragment_recovery(long):
    exclusion = 'Do not include cryptocurrency, biometric verification, or native mobile applications.'
    source = ('Show application status. ' * 50 if long else '') + exclusion
    raw = dict(confirmed=[item('biometric verification')], unclear=[], missing=[])
    if not long:
        with pytest.raises(AppError):
            await run(source, raw)
        return
    result = await run(source, raw)
    assert any(r.kind == 'exclusion' and r.evidence == exclusion for r in result.requirements.confirmed)
    assert not result.requirements.unclear

@pytest.mark.asyncio
async def test_long_operational_gate_and_calendar_month():
    gate = 'Do not confirm a reservation until availability has been verified.'
    date = 'Launch in May 2028.'
    optional = 'GIS integration is under consideration.'
    source = 'Customers can create reservations. ' * 40 + gate + ' ' + date + ' ' + optional
    raw = dict(confirmed=[item('Customers can create reservations.'), item(gate, 'constraint'),
                          dict(item(date, 'constraint'), category='timeline'), item(optional)], unclear=[], missing=[])
    result = await run(source, raw)
    assert any(r.evidence == gate and r.kind == 'constraint' for r in result.requirements.confirmed)
    assert any(r.evidence == date for r in result.requirements.confirmed)
    assert any(r.evidence == optional for r in result.requirements.unclear)

@pytest.mark.asyncio
async def test_changed_evidence_after_repair():
    exclusion = 'Do not include biometric verification or native mobile applications.'
    source = 'Show application status. ' * 50 + exclusion
    class Provider:
        calls = 0
        async def extract_json(self, *args, **kwargs):
            self.calls += 1
            return dict(confirmed=[item('invented feature' if self.calls == 1 else 'biometric verification')], unclear=[], missing=[])
    provider = Provider()
    result = await _analyze_with_provider(source, provider)
    assert provider.calls == 2
    assert any(r.kind == 'exclusion' and r.evidence == exclusion for r in result.requirements.confirmed)

@pytest.mark.asyncio
async def test_scholarship_excluded_fragment_preserves_verified_requirements():
    from pathlib import Path
    source = (Path(__file__).parent / 'fixtures/scholarship.txt').read_text(encoding='utf-8')
    statements = [
        item('Students should create profiles, submit scholarship applications, upload transcripts and income documents, track application status, receive notifications, respond to clarification requests, and download award letters.'),
        item('An application must not be marked complete until all required documents have been verified.', 'constraint'),
        item('If the applicant changes scholarship program, income category, institution, or submission period, eligibility must be recalculated before the application is resubmitted.', 'constraint'),
        dict(item('The maximum budget is ₹26,00,000.', 'constraint'), category='budget'),
        dict(item('The formal delivery deadline is July 31, 2028.', 'constraint'), category='timeline'),
    ]
    result = await run(source, dict(confirmed=statements + [item('biometric verification')], unclear=[], missing=[]))
    for statement in statements:
        assert any(r.evidence == statement['evidence'] for r in result.requirements.confirmed)
    assert any(r.kind == 'exclusion' and 'biometric verification' in r.evidence for r in result.requirements.confirmed)
    assert all(r.evidence in source for r in result.requirements.confirmed + result.requirements.unclear)

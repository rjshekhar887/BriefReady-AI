"""Source-preserving runtime constraints across unrelated domains."""

import pytest

from app.core.errors import ContractValidationError
from app.engines.requirements.evidence import verify_semantic_support


RUNTIME = [
    'Do not confirm a reservation until availability has been verified.',
    'Never process an order without verifying stock.',
    'Do not send duplicate notifications.',
    'Do not expose sensitive customer information.',
    'Customers must not access administrative settings.',
    'Do not delete audit records.',
    'Never transmit passwords.',
    'Do not store plaintext credentials.',
    'Do not disclose patient records.',
    'Do not execute unsigned scripts.',
    'If a guest changes dates, refresh availability.',
    'If inventory reaches zero, notify the warehouse manager.',
    'If a student submits homework, record the submission.',
    'If a patient cancels, update the appointment calendar.',
    'If a parcel arrives, notify the recipient.',
    'If a document changes, refresh the preview.',
    'If a sensor fails, display a warning.',
    'If a ticket expires, deny entry.',
    'If a job completes, send a notification.',
    'If a flight is cancelled, show alternatives.',
]


@pytest.mark.parametrize('source', RUNTIME)
def test_confirmed_runtime_constraint(source):
    verify_semantic_support(source, source, 'constraint', 'confirmed', source, 'constraint')


@pytest.mark.parametrize('feature', [
    'airport transfers', 'multilingual reports', 'mobile applications',
    'automated payroll', 'video consultations', 'international shipping',
    'loyalty rewards', 'inventory forecasts', 'student analytics', 'live chat',
])
def test_scope_approval_is_not_a_runtime_trigger(feature):
    source = f'Include {feature} only if management approves.'
    with pytest.raises(ContractValidationError):
        verify_semantic_support(source, source, 'deliverable', 'confirmed', source, 'scope')


def test_runtime_trigger_cannot_be_dropped():
    source = 'If a guest changes dates, refresh availability.'
    with pytest.raises(ContractValidationError):
        verify_semantic_support('Refresh availability.', source, 'constraint', 'confirmed', source, 'constraint')


def test_negative_runtime_rule_cannot_be_reversed():
    source = 'Do not send duplicate notifications.'
    with pytest.raises(ContractValidationError):
        verify_semantic_support('Send duplicate notifications.', source, 'constraint', 'confirmed', source, 'constraint')


def test_explicit_exclusion_cannot_be_a_positive_deliverable():
    source = 'Do not include online payments.'
    with pytest.raises(ContractValidationError):
        verify_semantic_support(source, source, 'deliverable', 'confirmed', source, 'scope')


@pytest.mark.parametrize('separator', [' ', '\n\n', '\n\nWe will provide branding assets.\n\n'])
@pytest.mark.parametrize('feature', ['reporting', 'notifications', 'analytics'])
def test_runtime_dependency_does_not_promote_unapproved_module(separator, feature):
    rule = f'When {feature} runs, administrators must receive audit records.'
    source = f'If management approves the {feature} module, include it in phase two.' + separator + rule
    with pytest.raises(ContractValidationError, match='unapproved scope'):
        verify_semantic_support(rule, rule, 'constraint', 'confirmed', source, 'constraint')

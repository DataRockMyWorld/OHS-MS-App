"""
AI assistant for the legal register: plain-language search, and proposed
updates from a legal change, regulator notice or client requirement.

- Off unless ANTHROPIC_API_KEY is set; keyword search works without it.
- The register (sources, requirements, renewals, decisions; no personal names)
  is sent with each request as a cached system block.
- Suggestions are proposals. Nothing changes until HSE accepts an item, and an
  accepted suggestion is saved through the normal services (same rules, same
  history, marked as AI). The AI can never record a compliance conclusion or a
  validated applicability decision: those need evidence and a person (HSP-613).
- HSP-613: news and summaries identify a change but must be checked against
  the authoritative source before they become an obligation; every suggestion
  carries the quote it rests on and the reviewer confirms the source.
"""
import json
import logging

import anthropic
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.context.constants import EventKind
from apps.context.services import ContextServiceError, require_manager
from .constants import Applicability, Kind, Priority
from .models import AiRequest, Decision, LegalSource, Renewal, Requirement
from .services import live, renewal_status, save_requirement, save_source

logger = logging.getLogger(__name__)

MAX_PROMPT_CHARS = 60_000

# Fields a suggestion may set on a requirement. Not status, last assessed or validated applicability.
SUGGESTIBLE = ['theme', 'clause', 'requirement', 'trigger', 'sites', 'accountable', 'supporting',
               'proposed_applicability', 'applicability_reason', 'required_evidence', 'cadence', 'regulator',
               'document_version', 'priority', 'caution', 'source_url', 'party', 'source_type']

SYSTEM = """You assist the HSE Manager of GPS Ghana Limited, a fuel pump installation, maintenance and \
tank-top engineering contractor working at client service stations across Ghana, with offices and stores in \
Accra and Kumasi. You work on GPS's register of legal and other OH&S requirements (ISO 45001 clauses 6.1.3 \
and 9.1.2; GPS procedure GPS-HSP-613).

The register is given below as JSON: legal sources (LAW01 …), legal obligations (GPS-LR-…), other \
requirements such as client rules and company policy (OR-…), renewals (REN-…) and applicability decisions \
(APR-…).

Rules you always follow:
- Rely only on the register and on text the user supplies. If they do not answer the question, say so. Never \
invent section numbers, deadlines, fines or thresholds.
- A blank or unverified compliance field is never compliant. Do not describe anything as compliant unless its \
compliance status says so.
- Say "to be verified against the official text" wherever the register marks a clause or source as unverified.
- Separate GPS's own duties from a client's, station owner's or transporter's.
- Cite register IDs exactly as written."""

ASK_SCHEMA = {
    'type': 'object',
    'properties': {
        'answer': {'type': 'string', 'description': 'Plain-language answer, a few short paragraphs at most.'},
        'refs': {'type': 'array', 'items': {'type': 'string'},
                 'description': 'Register IDs the answer relies on, most relevant first.'},
        'caveats': {'type': 'string', 'description': 'What is unverified or missing; empty if nothing.'},
    },
    'required': ['answer', 'refs', 'caveats'],
    'additionalProperties': False,
}

PROPOSE_SCHEMA = {
    'type': 'object',
    'properties': {
        'summary': {'type': 'string', 'description': 'What the text changes for GPS, in two or three sentences.'},
        'suggestions': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'action': {'type': 'string', 'enum': ['update', 'add_requirement', 'add_source']},
                    'ref': {'type': 'string', 'description': 'Existing ID to update; empty when adding.'},
                    'kind': {'type': 'string', 'enum': ['legal', 'other']},
                    'source_code': {'type': 'string',
                                    'description': 'For a new legal obligation: its LAW code (existing or the new '
                                                   'source you add). Empty otherwise.'},
                    'changes': {'type': 'array', 'items': {
                        'type': 'object',
                        'properties': {
                            'field': {'type': 'string', 'enum': SUGGESTIBLE + [
                                'title', 'citation', 'topic', 'status', 'note', 'url', 'code']},
                            'value': {'type': 'string'},
                        },
                        'required': ['field', 'value'], 'additionalProperties': False}},
                    'reason': {'type': 'string', 'description': 'Why this change follows from the text.'},
                    'quote': {'type': 'string', 'description': 'The exact sentence(s) of the supplied text it rests on.'},
                },
                'required': ['action', 'ref', 'kind', 'source_code', 'changes', 'reason', 'quote'],
                'additionalProperties': False,
            },
        },
        'verify': {'type': 'string', 'description': 'What HSE must check against the official text before accepting.'},
    },
    'required': ['summary', 'suggestions', 'verify'],
    'additionalProperties': False,
}

PROPOSE_TASK = """The text below may change GPS's legal or other requirements: a new or amended law, a regulator \
notice, a client HSE requirement, or a summary of one. Propose register changes that follow from it.

- "update": change fields of an existing entry (give its ref). Only fields the text supports.
- "add_requirement": a new obligation (kind "legal", with source_code) or other requirement (kind "other", with \
the party in "party"). Write "requirement" as the GPS-facing obligation or assessment question.
- "add_source": a new legal instrument (code: the next free LAW number; title, citation, topic, status, url).
- For "proposed_applicability" use one of: to_validate, direct, conditional, contractual, not_applicable. For \
"priority": critical, high, medium, low, to_prioritise.
- Never propose compliance results. Propose nothing the text does not support; an empty list is a valid answer.
- If the text is news or a summary rather than the official instrument, say in "verify" what must be checked.

Source of the text: {source}

<text>
{text}
</text>"""


class AiUnavailable(ContextServiceError):
    """The assistant is switched off or could not answer."""


def enabled() -> bool:
    return bool(settings.ANTHROPIC_API_KEY)


def register_snapshot(organization_id) -> str:
    """The register as compact JSON, in a stable order so the cached prefix stays identical between requests."""
    sources = [{'code': s.code, 'title': s.title, 'citation': s.citation, 'topic': s.topic, 'status': s.status,
                'verification': s.verification, 'superseded_by': s.superseded_by.code if s.superseded_by else '',
                'url': s.url, 'note': s.note}
               for s in live(LegalSource, organization_id).select_related('superseded_by').order_by('code')]
    reqs = [{k: v for k, v in {
        'ref': r.ref, 'kind': r.kind, 'source': r.source.code if r.source else '', 'party': r.party,
        'theme': r.theme, 'clause': r.clause, 'requirement': r.requirement, 'trigger': r.trigger, 'sites': r.sites,
        'accountable': r.accountable, 'supporting': r.supporting, 'applicability': r.get_applicability_display(),
        'applicability_reason': r.applicability_reason, 'required_evidence': r.required_evidence,
        'cadence': r.cadence, 'regulator': r.regulator, 'priority': r.get_priority_display(),
        'compliance_status': r.get_status_display(), 'last_assessed': str(r.last_assessed or ''),
        'next_review': str(r.review_due or ''), 'caution': r.caution, 'document_version': r.document_version,
    }.items() if v} for r in live(Requirement, organization_id).select_related('source').order_by('kind', 'ref')]
    renewals = [{'ref': r.ref, 'requirement': r.requirement.ref if r.requirement else '', 'type': r.document_type,
                 'asset': r.asset, 'holder': r.holder, 'expiry': str(r.expiry_date or ''),
                 'alert': renewal_status(r)[1]}
                for r in live(Renewal, organization_id).select_related('requirement').order_by('ref')]
    decisions = [{'ref': d.ref, 'requirements': d.requirement_refs, 'question': d.question,
                  'outcome': d.outcome or 'Not decided'} for d in live(Decision, organization_id).order_by('ref')]
    return json.dumps({'sources': sources, 'requirements': reqs, 'renewals': renewals, 'decisions': decisions},
                      ensure_ascii=False, separators=(',', ':'))


def _call(organization_id, user_text: str, schema: dict, effort: str) -> tuple[dict, str, str]:
    """One structured request; returns (parsed JSON, model, request id)."""
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=300, max_retries=2)
    try:
        response = client.beta.messages.create(
            model=settings.LEGAL_AI_MODEL,
            max_tokens=16000,
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',
            system=[{'type': 'text', 'text': SYSTEM},
                    {'type': 'text', 'text': f'<register>\n{register_snapshot(organization_id)}\n</register>',
                     'cache_control': {'type': 'ephemeral'}}],
            messages=[{'role': 'user', 'content': user_text}],
            output_config={'effort': effort, 'format': {'type': 'json_schema', 'schema': schema}},
        )
    except anthropic.AuthenticationError:
        raise AiUnavailable('The AI key is not valid. Ask the administrator to check ANTHROPIC_API_KEY.')
    except anthropic.RateLimitError:
        raise AiUnavailable('The AI service is busy. Try again in a minute.')
    except anthropic.BadRequestError as exc:
        logger.warning('Legal AI request rejected: %s', exc.message)
        raise AiUnavailable('The AI service could not take this request. Shorten the text and try again.')
    except anthropic.APIStatusError as exc:
        logger.warning('Legal AI request failed (%s): %s', exc.status_code, exc.message)
        raise AiUnavailable('The AI service is not available right now. Try again later.')
    except anthropic.APIConnectionError:
        raise AiUnavailable('The AI service could not be reached. Check the connection and try again.')
    if response.stop_reason == 'refusal':
        raise AiUnavailable('The AI declined this request. Rephrase it, or use the keyword search.')
    if response.stop_reason == 'max_tokens':
        raise AiUnavailable('The answer was too long and was cut off. Narrow the question or shorten the text.')
    text = next((b.text for b in response.content if b.type == 'text'), '')
    try:
        return json.loads(text), response.model, response._request_id or ''
    except json.JSONDecodeError:
        raise AiUnavailable('The AI answer could not be read. Try again.')


def start(*, organization_id, kind: str, prompt: str, source_note: str, by) -> AiRequest:
    """Record the request and hand it to the worker."""
    from .tasks import run_ai_request
    if kind == 'update':
        require_manager(by)
    if not enabled():
        raise AiUnavailable('The AI assistant is not switched on for this installation. Keyword search still works.')
    prompt = (prompt or '').strip()
    if not prompt:
        raise ContextServiceError('Type a question.' if kind == 'ask' else 'Paste the text of the change.')
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ContextServiceError(f'The text is longer than {MAX_PROMPT_CHARS:,} characters; paste the relevant part.')
    if kind == 'update' and not source_note.strip():
        raise ContextServiceError('Say where the text comes from (gazette, regulator letter, client document, news).')
    req = AiRequest.objects.create(organization_id=organization_id, kind=kind, prompt=prompt,
                                   source_note=source_note.strip()[:500], asked_by=by)
    transaction.on_commit(lambda: run_ai_request.delay(str(req.pk)))
    return req


def run(req: AiRequest) -> None:
    """Worker side: call the model and store the answer, or the reason it failed."""
    try:
        if req.kind == 'ask':
            data, model, rid = _call(req.organization_id, req.prompt, ASK_SCHEMA, 'low')
            known = set(live(Requirement, req.organization_id).values_list('ref', flat=True)) | set(
                live(LegalSource, req.organization_id).values_list('code', flat=True)) | set(
                live(Renewal, req.organization_id).values_list('ref', flat=True)) | set(
                live(Decision, req.organization_id).values_list('ref', flat=True))
            data['refs'] = [r for r in dict.fromkeys(data.get('refs', [])) if r in known]
        else:
            data, model, rid = _call(req.organization_id, PROPOSE_TASK.format(source=req.source_note, text=req.prompt),
                                     PROPOSE_SCHEMA, 'medium')
        req.result, req.model, req.request_id, req.status = data, model, rid, 'done'
    except AiUnavailable as exc:
        req.status, req.error = 'failed', str(exc)
    req.save(update_fields=['result', 'model', 'request_id', 'status', 'error'])


def _value(field: str, value: str):
    value = value.strip()
    if field == 'proposed_applicability':
        if value not in Applicability.values:
            raise ContextServiceError(f"'{value}' is not an applicability value.")
    if field == 'priority' and value not in Priority.values:
        raise ContextServiceError(f"'{value}' is not a priority.")
    return value


@transaction.atomic
def accept(req: AiRequest, index: int, *, by, edits: dict | None = None) -> str:
    """Save one suggestion (optionally edited by HSE) through the normal services; returns the ref it changed."""
    require_manager(by)
    req = AiRequest.objects.select_for_update().get(pk=req.pk)
    suggestions = req.result.get('suggestions', []) if req.kind == 'update' else []
    if not 0 <= index < len(suggestions):
        raise ContextServiceError('No such suggestion.')
    if index in req.applied:
        raise ContextServiceError('This suggestion has already been accepted.')
    s = suggestions[index]
    changes = {c['field']: c['value'] for c in s.get('changes', [])}
    changes.update(edits or {})
    org = req.organization_id
    note = f'AI suggestion accepted by {by.full_name} on {timezone.localdate():%d %b %Y}. Source: {req.source_note}. ' \
           f'Basis: "{s.get("quote", "")[:400]}"'
    if s['action'] == 'add_source':
        data = {k: v.strip() for k, v in changes.items() if k in ('code', 'title', 'citation', 'topic', 'status',
                                                                    'note', 'url')}
        if data.get('url') and not data['url'].startswith(('http://', 'https://')):
            data['url'] = ''
        data['verification'] = 'Verify'
        ref = save_source(organization_id=org, data=data, by=by, note=note).code
    else:
        data = {k: _value(k, v) for k, v in changes.items() if k in SUGGESTIBLE}
        if s['action'] == 'update':
            target = live(Requirement, org).filter(ref=s.get('ref', '').upper()).first()
            if target is None:
                raise ContextServiceError(f"{s.get('ref')} is not in the register.")
        else:
            target = None
            data['kind'] = Kind.OTHER if s.get('kind') == 'other' else Kind.LEGAL
            if data['kind'] == Kind.LEGAL:
                data['source'] = live(LegalSource, org).filter(code=s.get('source_code', '').upper()).first()
                if data['source'] is None:
                    raise ContextServiceError(f"Add source {s.get('source_code') or '(none given)'} first, then "
                                              'accept this obligation.')
            data.setdefault('applicability', Applicability.TO_VALIDATE)
        ref = save_requirement(organization_id=org, data=data, by=by, requirement=target, note=note,
                               event_kind=EventKind.AI).ref
    req.applied = [*req.applied, index]
    req.save(update_fields=['applied'])
    return ref

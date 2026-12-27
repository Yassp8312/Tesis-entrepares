/** Proyecciones de negocio según docs/contratos/openapi.json. */
import { anyObject, bool, choice, contactUrl, date, either, int, list, nullable, object, text, uuid, webUrl } from './shape.ts';
import type { Infer } from './shape.ts';

const contactKind = choice('email', 'phone', 'whatsapp', 'telegram');
const origin = choice('curated', 'declared');
const status = choice('pending', 'approved', 'rejected', 'withdrawn');
export const catalogName = object({ id: uuid, name: text(200), origin });
export const institution = object({ id: uuid, name: text(200), origin, kind: choice('university', 'research_center', 'productive', 'other') });
export const visibleContact = object({ kind: contactKind, value: text(320), label: nullable(text(80)), external_url: contactUrl });
const ownContact = object({ kind: contactKind, value: text(320), label: nullable(text(80)), external_url: contactUrl, id: uuid, is_visible: bool });
const education = object({ id: uuid, discipline: catalogName, institution, condition: choice('student', 'graduate'), declaration_status: choice('self_declared') });
const merit = object({ title: text(200), description: nullable(text(5000)), awarded_on: nullable(date) });
export const badge = object({ id: uuid, academic_scope_id: uuid, scope_name: text(200), awarded_at: date });
const profileText = { full_name: text(200), bio: nullable(text(5000)), experience_summary: nullable(text(5000)), experience_years: nullable(text(6)), interests: nullable(text(5000)) };
const profileFacts = { id: uuid, educations: list(education), merits: list(merit), personal_verified: bool, researcher_badges: list(badge), updated_at: date };
export const ownProfile = object({ ...profileText, ...profileFacts, contacts: list(ownContact), is_complete: bool });
export const profileSummary = object({ id: uuid, account_id: uuid, full_name: text(200), bio: nullable(text(5000)), educations: list(education), personal_verified: bool, researcher_badges: list(badge) });
export const profileDetail = object({ ...profileText, ...profileFacts, contacts: list(visibleContact), account_id: uuid });

const publicOwner = either(object({ kind: choice('personal') }), object({ kind: choice('organization'), organization_id: uuid, name: text(200) }));
const need = object({ description: text(5000), discipline_id: nullable(uuid) });
const funding = object({ estimated_amount: text(19), currency_code: text(3), coverage: choice('project', 'collaboration'), payment_kind: choice('one_off', 'monthly', 'other'), payment_detail: nullable(text(5000)) });
const visibility = choice('visible', 'hidden', 'removed');
const opportunityFields = { title: text(200), description: text(), area: text(150), responsible_label: text(200), needs: list(need), funding: nullable(funding), public_contacts: list(visibleContact), id: uuid, owner: publicOwner, lifecycle: choice('active', 'closed', 'expired'), published_at: date, expires_at: date, is_highlighted: bool };
const management = { owner_account_id: nullable(uuid), owner_organization_id: nullable(uuid), author_id: uuid, visibility, row_version: int, updated_at: date };
export const opportunityPublic = object(opportunityFields);
export const opportunityManaged = object({ ...opportunityFields, ...management, validity_revision: int });
export const lifecycleEvent = object({ id: uuid, opportunity_id: uuid, validity_revision: int, event_kind: choice('publish', 'close', 'extend', 'expire', 'reactivate'), actor_id: nullable(uuid), from_state: text(16), to_state: text(16), previous_expires_at: nullable(date), new_expires_at: date, created_at: date });

const eventDetail = object({ event_date: date, start_time: nullable(text(8)), time_zone: text(64), mode: choice('in_person', 'online', 'hybrid'), venue: nullable(text(5000)), participation_url: nullable(webUrl), contact: nullable(object({ kind: contactKind, value: text(320), label: nullable(text(80)) })) });
const publicationFields = { kind: choice('news', 'event'), title: text(200), body: text(), event: nullable(eventDetail), id: uuid, owner: publicOwner, published_at: date, is_highlighted: bool };
export const publicationPublic = object(publicationFields);
export const publicationManaged = object({ ...publicationFields, ...management, status: choice('published', 'withdrawn') });

export const scope = object({ id: uuid, institution_id: uuid, parent_id: nullable(uuid), name: text(200), kind: choice('institution', 'faculty', 'career', 'other') });
const decided = { evidence_reference: nullable(text()), decided_at: nullable(date), decision_reason: nullable(text()), created_at: date };
export const ownVerification = object({ id: uuid, method: choice('institutional_email', 'manual'), status, academic_scope_id: nullable(uuid), ...decided });
export const verification = object({ id: uuid, account_id: uuid, method: choice('institutional_email', 'manual'), status, academic_scope_id: nullable(uuid), decided_by: nullable(uuid), ...decided });
export const researcherRequest = object({ id: uuid, account_id: uuid, academic_scope_id: uuid, requested_by: uuid, justification: text(), decision: choice('pending', 'approved', 'rejected'), decided_by: nullable(uuid), decided_at: nullable(date), decision_reason: nullable(text()), created_at: date });
export const domain = object({ id: uuid, domain_ascii: text(253), institution_id: uuid, status: choice('pending', 'recognized', 'withdrawn'), evidence_reference: nullable(text()), decided_by: nullable(uuid), decided_at: nullable(date), created_at: date });
export const capability = object({ code: text(80), description: text(), is_delegable: bool });
export const grant = object({ id: uuid, account_id: uuid, capability_code: text(80), scope_kind: choice('global', 'academic', 'organization'), academic_scope_id: nullable(uuid), organization_id: nullable(uuid), granted_by: uuid, parent_grant_id: nullable(uuid), source: choice('bootstrap', 'delegation', 'administrative'), valid_from: date, valid_until: nullable(date), ended_at: nullable(date), ended_by: nullable(uuid), end_reason: nullable(text()), created_at: date });

const organizationKind = choice('university', 'private', 'state_other', 'other');
const organizationFields = { id: uuid, name: text(200), kind: organizationKind, description: nullable(text(5000)), verified: bool };
export const organizationPublic = object(organizationFields);
export const organizationManaged = object({ ...organizationFields, institution_id: nullable(uuid), updated_at: date });
export const organizationVerification = object({ id: uuid, organization_id: uuid, requested_by: uuid, status, decided_by: nullable(uuid), ...decided });
export const representation = object({ id: uuid, organization_id: uuid, account_id: uuid, granted_by: uuid, revoked_at: nullable(date), revoked_by: nullable(uuid), revocation_reason: nullable(text()), created_at: date });

export const highlight = object({ id: uuid, opportunity_id: nullable(uuid), publication_id: nullable(uuid), granted_by: uuid, starts_at: date, ends_at: nullable(date), revoked_at: nullable(date), revoked_by: nullable(uuid), created_at: date });
export const receipt = object({ id: uuid, submitted_at: date, status: choice('open', 'resolved') });
export const report = object({ id: uuid, opportunity_id: nullable(uuid), publication_id: nullable(uuid), reported_by: uuid, reason: text(), created_at: date });
export const hiddenContent = object({ kind: choice('opportunity', 'publication'), id: uuid, title: text(200), text: text(), hidden_at: date, reason: text() });
export const restoredContent = object({ kind: choice('opportunity', 'publication'), id: uuid, visibility: choice('visible') });
export const researcherAward = object({ id: uuid, account_id: uuid, academic_scope_id: uuid, awarded_by: uuid, justification: text(), awarded_at: date, ended_at: nullable(date), ended_by: nullable(uuid) });
export const moderationDecision = object({ id: uuid, report_id: uuid, decided_by: uuid, outcome: choice('violation', 'no_violation'), reason: text(), content_action: choice('none', 'hide', 'remove'), created_at: date });
export const measure = object({ id: uuid, account_id: uuid, source_decision_id: uuid, kind: choice('warning', 'ban'), starts_at: date, ends_at: nullable(date), note: nullable(text()), revoked_at: nullable(date), revoked_by: nullable(uuid), created_at: date, restrictions: list(object({ capability_code: text(80), context_kind: choice('personal', 'organization', 'both') })) });
export const reviewRequest = object({ id: uuid, measure_id: uuid, requested_by: uuid, reason: text(), created_at: date, resolution: nullable(object({ outcome: choice('upheld', 'revoked', 'replaced'), reason: text(5000), decided_at: date, replacement_measure_id: nullable(uuid) })) });
export const reviewDecision = object({ id: uuid, request_id: uuid, decided_by: uuid, outcome: choice('upheld', 'revoked', 'replaced'), reason: text(), replacement_measure_id: nullable(uuid), created_at: date });
export const auditEvent = object({ id: uuid, actor_kind: choice('account', 'system'), actor_account_id: nullable(uuid), context_kind: choice('personal', 'organization', 'system'), organization_id: nullable(uuid), academic_scope_id: nullable(uuid), action_code: text(80), resource_kind: text(80), resource_id: uuid, occurred_at: date, reason: nullable(text()), before_state: nullable(anyObject), after_state: nullable(anyObject), correlation_id: uuid });
export const recoveryRequest = object({ id: uuid, claimed_email: text(254), account_id: nullable(uuid), reply_contact: nullable(text()), statement: text(), status: choice('pending', 'approved', 'rejected'), decided_by: nullable(uuid), decided_at: nullable(date), decision_reason: nullable(text()), created_at: date });

export type ContactKind = Infer<typeof contactKind>;
export type CatalogName = Infer<typeof catalogName>;
export type OwnProfile = Infer<typeof ownProfile>;
export type ProfileSummary = Infer<typeof profileSummary>;
export type VisibleContact = Infer<typeof visibleContact>;
export type Education = Infer<typeof education>;
export type Funding = Infer<typeof funding>;
export type PublicOwner = Infer<typeof publicOwner>;
export type OpportunityPublic = Infer<typeof opportunityPublic>;
export type OpportunityManaged = Infer<typeof opportunityManaged>;
export type PublicationPublic = Infer<typeof publicationPublic>;
export type PublicationManaged = Infer<typeof publicationManaged>;
export type Scope = Infer<typeof scope>;

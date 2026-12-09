-- Read-only export of the human-decided candidates and the incident record,
-- for the reviewer backtest. Run on the VPS db container; emits JSON lines.
-- Each candidate carries the newest observation, the one review would publish.
\pset tuples_only on
\pset format unaligned
select json_build_object(
  'kind', 'candidate',
  'id', c.id, 'status', c.status, 'review_notes', c.review_notes,
  'created_at', c.created_at, 'reviewed_at', c.reviewed_at,
  'canonical_incident_id', c.canonical_incident_id,
  'observation', json_build_object(
     'payload', o.payload, 'confidence', o.confidence,
     'verification_confidence', o.verification_confidence,
     'verification', o.verification, 'event_type', o.event_type,
     'model_name', o.model_name),
  'source', json_build_object(
     'url', s.source_url, 'name', s.source_name, 'platform', s.source_platform,
     'title', s.title, 'body', s.body_excerpt,
     'published_at', s.published_at, 'captured_at', s.captured_at))
from incident_candidates c
join users u on u.id = c.reviewed_by and u.username = 'russ'
join lateral (select * from extracted_observations o where o.candidate_id = c.id
              order by o.created_at desc limit 1) o on true
join source_documents s on s.id = o.source_document_id;
select json_build_object(
  'kind', 'incident',
  'id', i.id, 'case_number', i.case_number, 'incident_date', i.incident_date,
  'country', i.country, 'state_province', i.state_province,
  'location', i.location_description, 'body_of_water', i.body_of_water,
  'lat', ST_Y(i.coordinates::geometry), 'lon', ST_X(i.coordinates::geometry),
  'classification', i.classification, 'fatal', i.fatal,
  'victim_activity', i.victim_activity, 'victim_age', i.victim_age,
  'victim_sex', i.victim_sex, 'victim_name', i.victim_name,
  'description', left(i.description, 600), 'submitted_at', i.submitted_at)
from incidents i where i.incident_date >= date '2015-01-01';

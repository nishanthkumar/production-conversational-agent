"""Proxy routes — forward Local Discovery API calls to ninar.ai."""

import os
import requests as http
from flask import request, jsonify, Response
from flask_login import login_required

from . import local_bp

NINAR_BASE = os.environ.get('NINAR_API_URL', 'https://ninar.ai')
TPS_AUTH_TOKEN = os.environ.get('TPS_AUTH_TOKEN', '')
TPS_EMAIL = os.environ.get('TPS_DEMO_EMAIL', 'demo@theperfumeshop.com')

# Persistent session for connection pooling + cookie persistence
_session = http.Session()


def _proxy(ninar_path, method='GET', json_body=None):
    """Forward a request to ninar.ai and return the response."""
    if not TPS_AUTH_TOKEN:
        return jsonify({'ok': False, 'error': 'TPS_AUTH_TOKEN is not configured.'}), 500
    url = f'{NINAR_BASE}{ninar_path}'
    headers = {
        'X-TPS-Auth': TPS_AUTH_TOKEN,
        'X-TPS-Email': TPS_EMAIL,
        'Content-Type': 'application/json',
        'X-Requested-With': 'XMLHttpRequest',
    }
    try:
        resp = _session.request(
            method=method,
            url=url,
            headers=headers,
            json=json_body,
            timeout=120,
        )
        return Response(
            resp.content,
            status=resp.status_code,
            content_type=resp.headers.get('Content-Type', 'application/json'),
        )
    except http.RequestException as e:
        return jsonify({'ok': False, 'error': f'Upstream error: {str(e)}'}), 502


# ── Business CRUD ──────────────────────────────────────────

@local_bp.route('/businesses', methods=['GET'])
@login_required
def list_businesses():
    return _proxy('/local/businesses')


@local_bp.route('/businesses', methods=['POST'])
@login_required
def create_business():
    return _proxy('/local/businesses', method='POST', json_body=request.get_json(silent=True))


@local_bp.route('/businesses/<int:bid>', methods=['PUT'])
@login_required
def update_business(bid):
    return _proxy(f'/local/businesses/{bid}', method='PUT', json_body=request.get_json(silent=True))


@local_bp.route('/businesses/<int:bid>', methods=['DELETE'])
@login_required
def delete_business(bid):
    return _proxy(f'/local/businesses/{bid}', method='DELETE')


# ── Scans ──────────────────────────────────────────────────

@local_bp.route('/scan', methods=['POST'])
@login_required
def start_scan():
    return _proxy('/local/scan', method='POST', json_body=request.get_json(silent=True))


@local_bp.route('/scan/<int:scan_id>/status', methods=['GET'])
@login_required
def scan_status(scan_id):
    return _proxy(f'/local/scan/{scan_id}/status')


@local_bp.route('/scan/<int:scan_id>', methods=['GET'])
@login_required
def get_scan(scan_id):
    return _proxy(f'/local/scan/{scan_id}')


@local_bp.route('/scan/<int:scan_id>', methods=['DELETE'])
@login_required
def delete_scan(scan_id):
    return _proxy(f'/local/scan/{scan_id}', method='DELETE')


@local_bp.route('/scans/<int:business_id>', methods=['GET'])
@login_required
def list_scans(business_id):
    return _proxy(f'/local/scans/{business_id}')


# ── Content Generation ────────────────────────────────────

@local_bp.route('/generate', methods=['POST'])
@login_required
def generate_content():
    return _proxy('/local/generate', method='POST', json_body=request.get_json(silent=True))


@local_bp.route('/generate-batch', methods=['POST'])
@login_required
def generate_batch():
    return _proxy('/local/generate-batch', method='POST', json_body=request.get_json(silent=True))


@local_bp.route('/content-status/<int:content_id>', methods=['GET'])
@login_required
def content_status(content_id):
    return _proxy(f'/local/content-status/{content_id}')


@local_bp.route('/content/<int:business_id>', methods=['GET'])
@login_required
def list_content(business_id):
    return _proxy(f'/local/content/{business_id}')


@local_bp.route('/content/<int:content_id>', methods=['DELETE'])
@login_required
def delete_content(content_id):
    return _proxy(f'/local/content/{content_id}', method='DELETE')


@local_bp.route('/content/<int:content_id>/publish', methods=['POST'])
@login_required
def publish_content(content_id):
    return _proxy(f'/local/content/{content_id}/publish', method='POST', json_body={})


@local_bp.route('/content/<int:content_id>/download', methods=['GET'])
@login_required
def download_content(content_id):
    return _proxy(f'/local/content/{content_id}/download')


# ── Discovery Prompts ─────────────────────────────────────

@local_bp.route('/discover-prompts', methods=['POST'])
@login_required
def discover_prompts():
    return _proxy('/local/discover-prompts', method='POST', json_body=request.get_json(silent=True))


# ── Geo validation (used by business creation) ────────────

@local_bp.route('/geo/validate-brand', methods=['POST'])
@login_required
def validate_brand():
    return _proxy('/geo/validate-brand', method='POST', json_body=request.get_json(silent=True))


# ── Score History ─────────────────────────────────────────

@local_bp.route('/score-history/<int:business_id>', methods=['GET'])
@login_required
def score_history(business_id):
    return _proxy(f'/local/score-history/{business_id}')

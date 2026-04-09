"""Proxy routes — AI Studio using cvknowledge APIs + ninar.ai social sharing."""

import os
import requests as http
from flask import request, jsonify, Response, stream_with_context
from flask_login import login_required

from . import studio_bp

# cvknowledge runs in the same Docker network
CV_BASE = os.environ.get('CVKNOWLEDGE_BASE_URL', 'http://cvknowledge:8080')
CV_API_KEY = os.environ.get('COGNITIVE_VIDEOS_API_KEY', '')
CV_TENANT_ID = os.environ.get('COGNITIVE_VIDEOS_TENANT_ID', 'cognitivevideos-company-admin')

# ninar.ai for social sharing
NINAR_BASE = os.environ.get('NINAR_API_URL', 'https://ninar.ai')
TPS_AUTH_TOKEN = os.environ.get('TPS_AUTH_TOKEN', '')
TPS_EMAIL = os.environ.get('TPS_DEMO_EMAIL', 'demo@theperfumeshop.com')

_session = http.Session()


def _cv_headers():
    """Headers for cvknowledge API calls."""
    return {
        'X-API-Key': CV_API_KEY,
        'X-Tenant-ID': CV_TENANT_ID,
        'Content-Type': 'application/json',
    }


def _cv_proxy(path, method='GET', json_body=None, timeout=120):
    """Forward a request to cvknowledge and return the response."""
    url = f'{CV_BASE}{path}'
    try:
        resp = _session.request(
            method=method,
            url=url,
            headers=_cv_headers(),
            json=json_body,
            timeout=timeout,
        )
        return Response(
            resp.content,
            status=resp.status_code,
            content_type=resp.headers.get('Content-Type', 'application/json'),
        )
    except http.RequestException as e:
        return jsonify({'ok': False, 'error': f'Upstream error: {str(e)}'}), 502


def _ninar_proxy(path, method='GET', json_body=None):
    """Forward a request to ninar.ai for social sharing."""
    if not TPS_AUTH_TOKEN:
        return jsonify({'ok': False, 'error': 'TPS_AUTH_TOKEN is not configured.'}), 500
    url = f'{NINAR_BASE}{path}'
    headers = {
        'X-TPS-Auth': TPS_AUTH_TOKEN,
        'X-TPS-Email': TPS_EMAIL,
        'Content-Type': 'application/json',
        'X-Requested-With': 'XMLHttpRequest',
    }
    try:
        resp = _session.request(
            method=method, url=url, headers=headers,
            json=json_body, timeout=120,
        )
        return Response(
            resp.content,
            status=resp.status_code,
            content_type=resp.headers.get('Content-Type', 'application/json'),
        )
    except http.RequestException as e:
        return jsonify({'ok': False, 'error': f'Upstream error: {str(e)}'}), 502


# ══════════════════════════════════════════════════════════
#  CHAT — SSE streaming to cvknowledge agent
# ══════════════════════════════════════════════════════════

@studio_bp.route('/chat', methods=['POST'])
@login_required
def chat():
    """Stream SSE from cvknowledge agent chat endpoint."""
    body = request.get_json(silent=True) or {}
    url = f'{CV_BASE}/api/v1/agent/chat'

    # Default to streaming
    if 'stream' not in body:
        body['stream'] = True

    try:
        resp = _session.post(
            url,
            headers=_cv_headers(),
            json=body,
            stream=True,
            timeout=600,
        )

        if not resp.ok:
            return Response(resp.content, status=resp.status_code,
                            content_type='application/json')

        def generate():
            try:
                for chunk in resp.iter_content(chunk_size=None):
                    if chunk:
                        yield chunk
            except Exception:
                pass
            finally:
                resp.close()

        return Response(
            stream_with_context(generate()),
            status=200,
            content_type=resp.headers.get('Content-Type', 'text/event-stream'),
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
            },
        )
    except http.RequestException as e:
        return jsonify({'error': f'Chat error: {str(e)}'}), 502


@studio_bp.route('/chat/resume', methods=['POST'])
@login_required
def chat_resume():
    """Resume/reconstruct chat session state."""
    body = request.get_json(silent=True) or {}
    return _cv_proxy('/api/v1/agent/chat/resume', method='POST', json_body=body)


# ══════════════════════════════════════════════════════════
#  SESSIONS
# ══════════════════════════════════════════════════════════

@studio_bp.route('/sessions/<session_id>/status', methods=['GET'])
@login_required
def session_status(session_id):
    return _cv_proxy(f'/api/v1/agent/sessions/{session_id}/status')


@studio_bp.route('/sessions/<session_id>/history', methods=['GET'])
@login_required
def session_history(session_id):
    return _cv_proxy(f'/api/v1/agent/sessions/{session_id}/history')


@studio_bp.route('/sessions', methods=['GET'])
@login_required
def list_sessions():
    return _cv_proxy('/api/v1/agent/sessions')


@studio_bp.route('/sessions/<session_id>', methods=['DELETE'])
@login_required
def delete_session(session_id):
    return _cv_proxy(f'/api/v1/agent/sessions/{session_id}', method='DELETE')


@studio_bp.route('/projects', methods=['GET'])
@login_required
def list_projects():
    return _cv_proxy('/api/v1/agent/projects')


# ══════════════════════════════════════════════════════════
#  IMAGE UPLOAD — for chat image attachments
# ══════════════════════════════════════════════════════════

@studio_bp.route('/upload', methods=['POST'])
@login_required
def upload_image():
    """Proxy file upload to cvknowledge (multipart)."""
    url = f'{CV_BASE}/api/v1/agent/upload'
    files = {}
    for key in request.files:
        f = request.files[key]
        files[key] = (f.filename, f.stream, f.content_type)

    try:
        headers = {'X-API-Key': CV_API_KEY, 'X-Tenant-ID': CV_TENANT_ID}
        resp = _session.post(url, headers=headers, files=files, timeout=60)
        return Response(resp.content, status=resp.status_code,
                        content_type=resp.headers.get('Content-Type', 'application/json'))
    except http.RequestException as e:
        return jsonify({'error': f'Upload error: {str(e)}'}), 502


# ══════════════════════════════════════════════════════════
#  IMAGE GENERATION — cvknowledge /api/v1/images/generate
# ══════════════════════════════════════════════════════════

@studio_bp.route('/generate-image', methods=['POST'])
@login_required
def generate_image():
    """Generate image via cvknowledge API."""
    body = request.get_json(silent=True) or {}
    prompt = body.get('prompt', '').strip()
    if not prompt:
        return jsonify({'error': 'Please enter an image prompt.'}), 400

    payload = {
        'prompt': prompt,
        'flow': body.get('flow', 'nano_banana'),
        'width': body.get('width', 1024),
        'height': body.get('height', 1024),
        'n': 1,
        'return_format': 'url',
    }

    # Optional reference image URLs
    images = body.get('images')
    if images:
        payload['images'] = images

    return _cv_proxy('/api/v1/images/generate', method='POST', json_body=payload, timeout=120)


# ══════════════════════════════════════════════════════════
#  VIDEO GENERATION — cvknowledge script-videos
# ══════════════════════════════════════════════════════════

@studio_bp.route('/generate-video', methods=['POST'])
@login_required
def generate_video():
    """Submit video generation job to cvknowledge."""
    body = request.get_json(silent=True) or {}
    prompt = body.get('prompt', '').strip()
    if not prompt:
        return jsonify({'error': 'Please enter a video prompt.'}), 400

    payload = {
        'prompt': prompt,
        'target_duration_seconds': body.get('duration', 30),
        'width': body.get('width', 1920),
        'height': body.get('height', 1080),
    }
    if body.get('script'):
        payload['script'] = body['script']
    if body.get('images'):
        payload['images'] = body['images']

    return _cv_proxy('/api/v1/script-videos/generate', method='POST', json_body=payload, timeout=30)


@studio_bp.route('/video-status/<job_id>', methods=['GET'])
@login_required
def video_status(job_id):
    """Poll video generation job status."""
    return _cv_proxy(f'/api/v1/script-videos/jobs/{job_id}')


# ══════════════════════════════════════════════════════════
#  SOCIAL SHARING — proxy to ninar.ai social endpoints
# ══════════════════════════════════════════════════════════

# -- Social Connection Status --

@studio_bp.route('/social/status', methods=['GET'])
@login_required
def social_status():
    """Get connection status for all social platforms."""
    return _ninar_proxy('/ads/social/status')


# -- Instagram --

@studio_bp.route('/social/instagram/connect', methods=['GET'])
@login_required
def instagram_connect():
    return _ninar_proxy('/ads/instagram/connect')


@studio_bp.route('/social/instagram/post', methods=['POST'])
@login_required
def instagram_post():
    body = request.get_json(silent=True) or {}
    return _ninar_proxy('/ads/instagram/api-post', method='POST', json_body=body)


# -- Facebook --

@studio_bp.route('/social/facebook/pages', methods=['GET'])
@login_required
def facebook_pages():
    return _ninar_proxy('/ads/facebook/pages')


@studio_bp.route('/social/facebook/post', methods=['POST'])
@login_required
def facebook_post():
    body = request.get_json(silent=True) or {}
    return _ninar_proxy('/ads/facebook/api-post', method='POST', json_body=body)


# -- LinkedIn --

@studio_bp.route('/social/linkedin/connect', methods=['GET'])
@login_required
def linkedin_connect():
    return _ninar_proxy('/ads/linkedin/connect')


@studio_bp.route('/social/linkedin/post', methods=['POST'])
@login_required
def linkedin_post():
    body = request.get_json(silent=True) or {}
    return _ninar_proxy('/ads/linkedin/api-post', method='POST', json_body=body)


# -- YouTube --

@studio_bp.route('/social/youtube/connect', methods=['GET'])
@login_required
def youtube_connect():
    return _ninar_proxy('/ads/youtube/connect')


@studio_bp.route('/social/youtube/upload', methods=['POST'])
@login_required
def youtube_upload():
    body = request.get_json(silent=True) or {}
    return _ninar_proxy('/ads/youtube/api-upload', method='POST', json_body=body)

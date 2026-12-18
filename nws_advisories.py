#!/usr/bin/env python3
"""Standalone, paginated NWS advisory display for the configured park point."""
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import threading
import time
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFont

import theme

log = logging.getLogger(__name__)
REFRESH_SECONDS = 2 * 60 * 60
LAT = float(os.getenv('NWS_LAT', '37.01144811108972'))
LON = float(os.getenv('NWS_LON', '-121.70544157229918'))
USER_AGENT = os.getenv('NWS_USER_AGENT', 'madonna-campsites/1.0 (admin@example.com)')
TIMEOUT = float(os.getenv('DATA_TIMEOUT', '8'))
try:
    LOCAL_TZ = ZoneInfo(os.getenv('TZ_NAME', 'America/Los_Angeles'))
except Exception:
    LOCAL_TZ = timezone.utc


def font(size, bold=False):
    return theme.font(size, 'bold' if bold else 'regular')


def wrap_text(text, draw, face, width):
    """Pixel-wrap paragraphs, splitting even long URLs without dropping text."""
    lines = []
    for paragraph in re.split(r'\n\s*\n', str(text).strip()):
        words = paragraph.split()
        line = ''
        for word in words:
            candidate = f'{line} {word}' if line else word
            if draw.textlength(candidate, font=face) <= width:
                line = candidate
                continue
            if line:
                lines.append(line)
                line = ''
            while word and draw.textlength(word, font=face) > width:
                cut = 1
                while cut < len(word) and draw.textlength(word[:cut + 1], font=face) <= width:
                    cut += 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
        lines.append('')
    return lines[:-1] if lines else []


def timestamp(value):
    if not value:
        return 'Not specified'
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(LOCAL_TZ).strftime('%b %d, %I:%M %p %Z')
    except (ValueError, TypeError):
        return str(value)


def advisory_text(alert):
    """Keep the complete headline, affected area, description, and instructions."""
    sections = [alert.get('event') or 'NWS advisory']
    for key, label in [('headline', 'Headline'), ('severity', 'Severity'),
                       ('urgency', 'Urgency'), ('certainty', 'Certainty'),
                       ('areaDesc', 'Affected area')]:
        if alert.get(key):
            sections.append(f'{label}: {alert[key]}')
    for key, label in [('effective', 'Effective'), ('onset', 'Starts'), ('ends', 'Ends'), ('expires', 'Expires')]:
        if alert.get(key):
            sections.append(f'{label}: {timestamp(alert[key])}')
    sections.append('Details:\n' + (alert.get('description') or 'No additional description supplied by NWS.'))
    if alert.get('instruction'):
        sections.append('Instructions:\n' + alert['instruction'])
    return '\n\n'.join(sections)


def render_pages(alerts, *, fetched_at=None, error=None, width=800, height=480):
    """Render every line across as many full-size pages as necessary."""
    body = font(16)
    footer = font(14)
    margin = 24
    content_width = width - 2 * margin
    line_height = max(20, body.getbbox('Ag')[3] - body.getbbox('Ag')[1] + 5)
    banner = 'Last successful data shown; NWS refresh failed.' if error and fetched_at else 'NWS request failed; current conditions unknown.'
    top = theme.HEADER_H + theme.ACCENT_H + (42 if error else 12)
    bottom = height - 48
    capacity = max(1, (bottom - top) // line_height)
    draw = theme.drawer(Image.new('L', (width, height), 255))
    if alerts:
        texts = [advisory_text(alert) for alert in alerts]
    elif error:
        texts = ['Unable to retrieve NWS advisories.\n\nPlease try again later. This does not mean there are no active advisories.']
    else:
        texts = ['No active NWS advisories.\n\nThere are currently no active NWS alerts for Mount Madonna.']
    chunks = []
    for text in texts:
        lines = wrap_text(text, draw, body, content_width)
        chunks.extend(lines[i:i + capacity] for i in range(0, len(lines), capacity))
    pages = []
    checked = fetched_at.astimezone(LOCAL_TZ).strftime('%b %d %I:%M %p %Z') if fetched_at else 'Unavailable'
    headings = {(alert.get('event') or 'NWS advisory') for alert in alerts or []}
    section_labels = ('Details:', 'Instructions:')
    for index, lines in enumerate(chunks):
        image = theme.new_canvas(width, height)
        d = theme.drawer(image)
        theme.draw_header(d, width, 'NWS Advisories - Mount Madonna',
                          detail=f'{len(alerts)} active' if alerts else '',
                          safe_left=margin, safe_right=margin)
        if alerts:
            # Same signal as the footer badge on the park screens.
            d.rectangle([0, theme.HEADER_H, width, theme.HEADER_H + theme.ACCENT_H - 1], fill=theme.RED)
        if error:
            # Short status banner; full API errors remain in logs.
            band_y = theme.HEADER_H + theme.ACCENT_H + 6
            d.rounded_rectangle([margin, band_y, width - margin, band_y + 28], radius=6, fill=theme.YELLOW)
            d.text((margin + 10, band_y + 14), banner, font=font(15, bold=True), fill=theme.BLACK, anchor='lm')
        y = top
        for line in lines:
            if line in headings:
                d.text((margin, y), line, font=theme.font(20, 'serif'), fill=theme.RED)
            elif line in section_labels:
                d.text((margin, y), line, font=font(16, bold=True), fill=theme.BLUE)
            else:
                label, sep, rest = line.partition(': ')
                if sep and label in _FIELD_LABELS:
                    d.text((margin, y), label + sep, font=font(16, bold=True), fill=theme.BLUE)
                    d.text((margin + d.textlength(label + sep, font=font(16, bold=True)), y), rest,
                           font=body, fill=theme.BLACK)
                else:
                    d.text((margin, y), line, font=body, fill=theme.BLACK)
            y += line_height
        theme.rule(d, margin, width - margin, height - 43)
        d.text((margin, height - 35), f'Checked: {checked}', font=footer, fill=theme.BLACK)
        navigation = f'Page {index + 1}/{len(chunks)} | D: next page'
        d.text((width - margin - d.textlength(navigation, font=footer), height - 35), navigation,
               font=footer, fill=theme.BLUE)
        pages.append(theme.finalize(image, (width, height)))
    return pages


_FIELD_LABELS = {'Headline', 'Severity', 'Urgency', 'Certainty', 'Affected area',
                 'Effective', 'Starts', 'Ends', 'Expires'}


class AdvisoryProgram:
    """Independent two-hour cache; preserve and label last data on fetch errors."""
    def __init__(self):
        self.alerts = None
        self.fetched_at = None
        self.error = None
        self.last_attempt = None
        self.lock = threading.Lock()

    def pages(self, *, force=False, width=800, height=480):
        with self.lock:
            now = time.monotonic()
            if force or self.last_attempt is None or now - self.last_attempt >= REFRESH_SECONDS:
                try:
                    response = requests.get('https://api.weather.gov/alerts/active',
                                            params={'point': f'{LAT},{LON}'},
                                            headers={'User-Agent': USER_AGENT, 'Accept': 'application/geo+json'},
                                            timeout=TIMEOUT)
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict) or not isinstance(payload.get('features'), list):
                        raise ValueError('NWS response has no alert feature list')
                    alerts = []
                    for feature in payload['features']:
                        props = feature.get('properties')
                        if not isinstance(props, dict):
                            raise ValueError('NWS alert properties are missing')
                        if props.get('status', 'Actual') == 'Actual' and props.get('messageType') != 'Cancel':
                            alerts.append(props)
                    self.alerts = alerts
                    self.fetched_at = datetime.now(timezone.utc)
                    self.error = None
                except Exception as exc:
                    self.error = str(exc)
                    log.warning('NWS detailed advisory fetch failed: %s', exc)
                self.last_attempt = now
            return render_pages(self.alerts or [], fetched_at=self.fetched_at, error=self.error,
                                width=width, height=height)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    output = Path(os.getenv('OUTPUT_ADVISORIES', 'render_advisories.png'))
    for index, page in enumerate(AdvisoryProgram().pages(force=True)):
        target = output if index == 0 else output.with_name(f'{output.stem}_{index + 1}{output.suffix}')
        page.save(target, format='PNG')
        print(f'Saved {target}')

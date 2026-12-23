import json, os, re, subprocess, urllib.parse, ctypes
from datetime import datetime
from pathlib import Path
from typing import Dict, List

class JarvisSuite:
    def __init__(self, base_dir: Path = None):
        self.base_dir = Path(base_dir) if base_dir else Path(__file__).resolve().parents[2]
        self.vault_dir = self.base_dir / 'data' / 'vault'
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.captures_dir = self.base_dir / 'data' / 'captures'
        self.captures_dir.mkdir(parents=True, exist_ok=True)

    def _vision_infer(self, image_path: Path, prompt: str) -> str:
        import ollama
        installed = [m.get('model', '') for m in ollama.list().get('models', [])]
        vm = next((m for p in ('qwen2.5vl', 'qwen3-vl', 'minicpm-v', 'llava', 'moondream') for m in installed if p in m.lower()), None)
        if not vm:
            return 'No Ollama vision model installed.'
        resp = ollama.chat(model=vm, messages=[{'role': 'user', 'content': prompt, 'images': [str(image_path)]}])
        return ' '.join(str(resp.get('message', {}).get('content', '')).split()).strip()

    def analyze_screen(self, prompt: str = '') -> Dict:
        import mss, mss.tools
        ts = datetime.now().strftime('%Y%m%d-%H%M%S')
        img = self.captures_dir / f'screen-{ts}.png'
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1])
            mss.tools.to_png(shot.rgb, shot.size, output=str(img))
        ans = self._vision_infer(img, prompt or 'Summarize the active window, code, errors, or key details on this screen concisely.')
        return {'status': 'analyzed', 'path': str(img), 'analysis': ans}

    def glasses_process(self, image_path: Path = None, text: str = '', target_lang: str = 'Tamil') -> Dict:
        obs = self._vision_infer(Path(image_path), 'Identify the main object, text, or scene in front of the smart glasses user in 1-2 crisp sentences.') if (image_path and Path(image_path).exists()) else ''
        src = text or obs
        trans = src
        if src:
            try:
                import ollama
                r = ollama.chat(model='qwen3:8b', messages=[{'role': 'user', 'content': f'Translate clearly into natural {target_lang} (return only the translation): {src}'}])
                trans = str(r.get('message', {}).get('content', '')).strip()
            except Exception:
                pass
        return {'observation': obs, 'translation': trans, 'hud_overlay': {'title': (obs or src)[:48], 'subtitle': trans[:64], 'wireframe_cube': [[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]]}}

    def scrape_and_log_jobs(self, role: str = 'Data Analyst', location: str = 'Coimbatore, Tamil Nadu, India', site: str = 'linkedin', auto_log: bool = True) -> Dict:
        qr, ql = urllib.parse.quote_plus(role), urllib.parse.quote_plus(location)
        sr = re.sub(r'[^a-z0-9]+', '-', role.lower()).strip('-')
        sl = re.sub(r'[^a-z0-9]+', '-', location.split(',')[0].lower()).strip('-')
        url = ('https://www.' + 'naukri' + f'.com/{sr}-jobs-in-{sl}') if site == 'naukri' else ('https://www.' + 'linkedin' + f'.com/jobs/search/?keywords={qr}&location={ql}')
        jobs = []
        try:
            from playwright.sync_api import sync_playwright
            from bs4 import BeautifulSoup
            with sync_playwright() as pw:
                b = pw.chromium.launch(headless=True)
                pg = b.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0 Safari/537.36').new_page()
                pg.goto(url, wait_until='domcontentloaded', timeout=25000)
                pg.wait_for_timeout(2500)
                html = pg.content()
                b.close()
            soup = BeautifulSoup(html, 'html.parser')
            for card in soup.select('ul.jobs-search__results-list li, div.base-card')[:12]:
                te, ce, le, ae = card.select_one('h3.base-search-card__title, a.base-card__full-link'), card.select_one('h4.base-search-card__subtitle, a.hidden-nested-link'), card.select_one('span.job-search-card__location'), card.select_one('a.base-card__full-link')
                if te and ae:
                    t = ' '.join(te.get_text(' ', strip=True).split())
                    c = ' '.join(ce.get_text(' ', strip=True).split()) if ce else 'Company'
                    l = ' '.join(le.get_text(' ', strip=True).split()) if le else location
                    h = ae['href'].split('?')[0]
                    if t and h.startswith('http'):
                        if not any(j['url'] == h for j in jobs):
                            if not any(j['url'] == h for j in jobs):
                                jobs.append({'title': t, 'company': c, 'location': l, 'url': h, 'source': site.title()})
            if not jobs:
                for a in soup.find_all('a', href=True):
                    h = urllib.parse.urljoin(url, a['href'])
                    t = ' '.join(a.get_text(' ', strip=True).split())
                    if len(t) >= 8 and any(k in h.lower() for k in ('/jobs/view/', 'job-listings', '/viewjob')) and not any(j['url'] == h for j in jobs):
                        jobs.append({'title': t[:90], 'company': site.title(), 'location': location, 'url': h, 'source': site.title()})
                    if len(jobs) >= 12:
                        break
        except Exception as err:
            return {'success': False, 'error': str(err), 'search_url': url, 'jobs': []}
        logged = 0
        if auto_log and jobs:
            try:
                from app.job_tracker import JobTracker
                tr = JobTracker(self.base_dir / 'data' / 'job_tracker.xlsx')
                ex = {r.get('Company', '').lower() + '|' + r.get('Job Title', '').lower() for r in tr.list_recent(limit=200)}
                for j in jobs[:5]:
                    k = j['company'].lower() + '|' + j['title'].lower()
                    if k not in ex:
                        tr.add_application(company=j['company'], job_title=j['title'], status='Saved', source=j['source'], notes=j['location'] + ' | ' + j['url'])
                        logged += 1
            except Exception:
                pass
        return {'success': True, 'role': role, 'location': location, 'site': site, 'search_url': url, 'jobs': jobs, 'logged_to_excel': logged}

    def system_control(self, command: str) -> Dict:
        cmd = command.lower().strip()
        if 'brightness' in cmd:
            import screen_brightness_control as sbc
            cur = sbc.get_brightness(display=0)
            val = cur[0] if isinstance(cur, list) else int(cur)
            num = re.search(r'(\d{1,3})', cmd)
            tgt = max(5, min(100, int(num.group(1)))) if num else (min(100, val + 20) if any(w in cmd for w in ('up', 'increase', 'high', 'max')) else max(10, val - 20))
            sbc.set_brightness(tgt)
            return {'status': 'ok', 'action': 'brightness', 'value': f'{tgt}%', 'message': f'Brightness set to {tgt}%.'}
        if any(w in cmd for w in ('volume', 'mute', 'unmute', 'sound')):
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            from comtypes import CLSCTX_ALL
            vol = AudioUtilities.GetSpeakers().Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
            if 'mute' in cmd and 'unmute' not in cmd:
                vol.SetMute(1, None)
                return {'status': 'ok', 'action': 'mute', 'message': 'System audio muted.'}
            if 'unmute' in cmd:
                vol.SetMute(0, None)
                return {'status': 'ok', 'action': 'unmute', 'message': 'System audio unmuted.'}
            cur = round(vol.GetMasterVolumeLevelScalar() * 100)
            num = re.search(r'(\d{1,3})', cmd)
            tgt = max(0, min(100, int(num.group(1)))) if num else (min(100, cur + 15) if any(w in cmd for w in ('up', 'increase', 'high', 'louder')) else max(0, cur - 15))
            vol.SetMasterVolumeLevelScalar(tgt / 100.0, None)
            return {'status': 'ok', 'action': 'volume', 'value': f'{tgt}%', 'message': f'Volume set to {tgt}%.'}
        if 'lock' in cmd:
            ctypes.windll.user32.LockWorkStation()
            return {'status': 'ok', 'action': 'lock', 'message': 'Workstation locked.'}
        import psutil
        cpu, ram, bat = psutil.cpu_percent(interval=0.4), psutil.virtual_memory(), psutil.sensors_battery()
        bs = (str(bat.percent) + '% (' + ('Charging' if bat.power_plugged else 'On Battery') + ')') if bat else 'AC Power'
        return {'status': 'ok', 'action': 'telemetry', 'message': f'CPU: {cpu}% | RAM: {ram.percent}% | Power: {bs}'}

    def query_vault(self, question: str) -> Dict:
        files = list(self.vault_dir.glob('**/*.*'))
        if not files:
            return {'status': 'empty', 'message': f'Vault ({self.vault_dir}) is empty. Drop your resume or notes there first.'}
        qw = set(re.findall(r'[a-z0-9]{3,}', question.lower()))
        snips = sorted([(sum(1 for w in qw if w in f.read_text(encoding='utf-8', errors='ignore').lower()), f.name, f.read_text(encoding='utf-8', errors='ignore')[:1500]) for f in files[:25] if f.suffix.lower() in {'.txt', '.md', '.csv', '.json', '.py'}], key=lambda x: x[0], reverse=True)
        return {'status': 'ok', 'files_indexed': len(files), 'context': '\n\n'.join(f'[{n}]\n{b}' for _, n, b in snips[:3])}

    def window_control(self, command: str) -> Dict:
        import ctypes, psutil
        from ctypes import wintypes
        cmd = command.lower().strip()
        u = ctypes.windll.user32
        op = "minimize" if any(w in cmd for w in ("minimise","minimize","hide")) else ("maximize" if any(w in cmd for w in ("maximise","maximize","full")) else ("snap_left" if "snap left" in cmd else ("snap_right" if "snap right" in cmd else ("close" if any(w in cmd for w in ("close","quit","exit")) else "focus"))))
        tgt = re.sub(r"\b(minimise|minimize|maximise|maximize|restore|snap\s+left|snap\s+right|focus|bring\s+up|switch\s+to|close|quit|exit|window|app|the|please|my)\b", " ", cmd).strip()
        aliases = {"chrome":"chrome","browser":"chrome","edge":"msedge","code":"code","vs code":"code","vscode":"code","notepad":"notepad","explorer":"explorer","spotify":"spotify","excel":"excel","word":"winword","vlc":"vlc"}
        hint = aliases.get(tgt, tgt)
        hit = [None, ""]
        WND = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, l):
            if not u.IsWindowVisible(h): return True
            ln = u.GetWindowTextLengthW(h)
            if ln <= 0: return True
            buf = ctypes.create_unicode_buffer(ln + 1)
            u.GetWindowTextW(h, buf, ln + 1)
            ttl = buf.value.strip()
            if not ttl or "FRIDAY" in ttl.upper(): return True
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value in (os.getpid(), psutil.Process(os.getpid()).ppid()): return True
            try: pn = psutil.Process(pid.value).name().lower()
            except Exception: pn = ""
            if not hint or hint in pn or hint in ttl.lower():
                hit[0], hit[1] = h, ttl
                return False
            return True
        u.EnumWindows(WND(cb), 0)
        if not hit[0]: return {"status":"not_found", "message":"No open window found."}
        sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        if op == "minimize": u.ShowWindow(hit[0], 6); return {"status":"done", "message":"Minimised " + hit[1]}
        if op == "maximize": u.ShowWindow(hit[0], 3); u.SetForegroundWindow(hit[0]); return {"status":"done", "message":"Maximised " + hit[1]}
        if op == "snap_left": u.ShowWindow(hit[0], 9); u.MoveWindow(hit[0], 0, 0, sw//2, sh-40, True); return {"status":"done", "message":"Snapped left " + hit[1]}
        if op == "snap_right": u.ShowWindow(hit[0], 9); u.MoveWindow(hit[0], sw//2, 0, sw//2, sh-40, True); return {"status":"done", "message":"Snapped right " + hit[1]}
        if op == "close": u.PostMessageW(hit[0], 0x0010, 0, 0); return {"status":"done", "message":"Closed " + hit[1]}
        u.ShowWindow(hit[0], 9); u.SetForegroundWindow(hit[0]); return {"status":"done", "message":"Focused " + hit[1]}

    def live_weather(self, city: str = "Coimbatore") -> Dict:
        import urllib.request
        c = re.sub(r"\b(what\s+is|whats|tell\s+me|check|current|today|live|weather|temperature|forecast|in|at|for|now|please)\b", " ", city.lower()).strip().title() or "Coimbatore"
        try:
            gu = "https://geocoding-api." + "open-meteo" + ".com/v1/search?name=" + urllib.parse.quote(c) + "&count=1&language=en&format=json"
            with urllib.request.urlopen(gu, timeout=8) as r:
                res = json.loads(r.read().decode("utf-8")).get("results") or []
            lat, lon, lbl = (res[0]["latitude"], res[0]["longitude"], res[0].get("name", c)) if res else (11.0168, 76.9558, "Coimbatore")
            wu = "https://api." + "open-meteo" + ".com/v1/forecast?latitude=" + str(lat) + "&longitude=" + str(lon) + "&current=temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code&timezone=auto"
            with urllib.request.urlopen(wu, timeout=8) as r:
                cur = json.loads(r.read().decode("utf-8")).get("current", {})
            codes = {0:"Clear sky",1:"Mainly clear",2:"Partly cloudy",3:"Overcast",45:"Foggy",51:"Light drizzle",61:"Light rain",63:"Moderate rain",80:"Rain showers",95:"Thunderstorm"}
            cond = codes.get(int(cur.get("weather_code", 0)), "Clear")
            return {"status":"ok", "city":lbl, "message": f"{lbl}: {cur.get('temperature_2m')} C ({cond}), feels like {cur.get('apparent_temperature')} C, humidity {cur.get('relative_humidity_2m')}%, wind {cur.get('wind_speed_10m')} km/h."}
        except Exception as err:
            return {"status":"error", "message": "Weather error: " + str(err)}

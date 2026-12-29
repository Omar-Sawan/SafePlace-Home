"""Generate the team's selectable-text setup guide; never runs its shell commands."""
from pathlib import Path
from html import escape
import json
import shutil

from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
    Flowable, KeepTogether,
)
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/pdf'
OUT.mkdir(parents=True, exist_ok=True)
PDF = OUT / 'SafePlace-Team-Setup-2.3.3.pdf'
TXT = OUT / 'SafePlace-Team-Commands-2.3.3.txt'
URL = 'https://YOUR-SAFEPLACE-DOMAIN'
FONT = Path('C:/Windows/Fonts')
for name, filename in [('Body', 'arial.ttf'), ('Bold', 'arialbd.ttf'), ('Code', 'consola.ttf')]:
    pdfmetrics.registerFont(TTFont(name, str(FONT / filename)))
CYAN = colors.HexColor('#087E8B')
NAVY = colors.HexColor('#122D3E')
INK = colors.HexColor('#223847')
MUTED = colors.HexColor('#536775')
PALE = colors.HexColor('#EFF8FA')
LINE = colors.HexColor('#CCDDE2')
WIDTH = A4[0] - 88
styles = {
    'body': ParagraphStyle('body', fontName='Body', fontSize=10.5, leading=14.7, textColor=INK, spaceAfter=8),
    'small': ParagraphStyle('small', fontName='Body', fontSize=9.1, leading=12.5, textColor=MUTED, spaceAfter=7),
    'title': ParagraphStyle('title', fontName='Bold', fontSize=25, leading=29, textColor=NAVY, spaceAfter=12),
    'step': ParagraphStyle('step', fontName='Bold', fontSize=13, leading=17, textColor=CYAN, spaceBefore=9, spaceAfter=8, keepWithNext=True),
    'table': ParagraphStyle('table', fontName='Body', fontSize=9.3, leading=12.5, textColor=INK),
    'th': ParagraphStyle('th', fontName='Bold', fontSize=9.3, leading=12.5, textColor=colors.white),
}
story = []
commands = []


def para(text, style='body'):
    story.append(Paragraph(text, styles[style]))


def step(number, title):
    para(f'{number}. {title}', 'step')


def title(text, subtitle):
    para(text, 'title')
    para(subtitle, 'small')


def note(text):
    t = Table([[Paragraph(text, styles['small'])]], colWidths=[WIDTH])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), PALE), ('BOX', (0, 0), (-1, -1), .7, LINE),
        ('LEFTPADDING', (0, 0), (-1, -1), 11), ('RIGHTPADDING', (0, 0), (-1, -1), 11),
        ('TOPPADDING', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.extend([t, Spacer(1, 9)])


class CommandBox(Flowable):
    def __init__(self, label, value):
        Flowable.__init__(self)
        self.label, self.value = label, value.strip('\n')
        self.lines = self.value.splitlines()
        self.width = WIDTH
        self.height = 34 + 13 * len(self.lines)
        for line in self.lines:
            assert pdfmetrics.stringWidth(line, 'Code', 9.2) <= WIDTH - 24, f'Command too wide: {line}'

    def draw(self):
        c = self.canv
        c.setFillColor(colors.HexColor('#F3F7F9'))
        c.setStrokeColor(LINE)
        c.roundRect(0, 0, WIDTH, self.height, 6, fill=1, stroke=1)
        c.setFillColor(CYAN)
        c.setFont('Bold', 8.3)
        c.drawString(12, self.height - 16, self.label)
        text = c.beginText(12, self.height - 33)
        text.setFont('Code', 9.2)
        text.setLeading(13)
        text.setFillColor(NAVY)
        for line in self.lines:
            text.textLine(line)
        c.drawText(text)


def cmd(label, value):
    commands.append((label, value.strip('\n')))
    story.extend([CommandBox(label, value), Spacer(1, 10)])


def table(rows, widths=(130, WIDTH - 130)):
    data = [[Paragraph(escape(cell), styles['th' if i == 0 else 'table']) for cell in row]
            for i, row in enumerate(rows)]
    t = Table(data, colWidths=list(widths), hAlign='LEFT')
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), CYAN),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F3F8FA')]),
        ('GRID', (0, 0), (-1, -1), .45, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 9), ('RIGHTPADDING', (0, 0), (-1, -1), 9),
        ('TOPPADDING', (0, 0), (-1, -1), 8), ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.extend([t, Spacer(1, 10)])


class Connection(Flowable):
    def __init__(self):
        Flowable.__init__(self)
        self.width = WIDTH
        self.height = 87

    def draw(self):
        c = self.canv
        boxes = [(0, 'Your laptop / phone', 'Browser + Android'),
                 (181, "Omar's PC", 'Dashboard + AI + speech'),
                 (362, 'Your Raspberry Pi', 'Agent + wired hardware')]
        for x, line1, line2 in boxes:
            c.setFillColor(PALE)
            c.setStrokeColor(LINE)
            c.roundRect(x, 21, 145, 52, 6, fill=1, stroke=1)
            c.setFillColor(NAVY)
            c.setFont('Bold', 9.4)
            c.drawCentredString(x + 72.5, 52, line1)
            c.setFont('Body', 8)
            c.drawCentredString(x + 72.5, 37, line2)
        c.setStrokeColor(CYAN)
        c.setFillColor(CYAN)
        for x in [145, 326]:
            c.setLineWidth(1.2)
            c.line(x + 4, 47, x + 31, 47)
            c.line(x + 4, 47, x + 9, 50)
            c.line(x + 4, 47, x + 9, 44)
            c.line(x + 31, 47, x + 26, 50)
            c.line(x + 31, 47, x + 26, 44)
        c.setFont('Body', 8)
        c.drawCentredString(WIDTH / 2, 4, 'The Pi connects outbound to the same online server. No extra Pi tunnel is needed.')


def newpage():
    story.append(PageBreak())


# PAGE 1
title('Connect your team\'s hardware', 'SafePlace 2.3.3 | Step-by-step guide | Copyable command boxes')
para('Use this guide after downloading <b>SafePlace-Team-Hardware-2.3.3.zip</b>. '
     'Your laptop helps you set up the Raspberry Pi. The Pi reads the sensors and operates the fan/servo. '
     'The dashboard, chatbot, voice recognition and spelling correction stay on Omar\'s PC.')
story.append(Connection())
step(1, 'Extract the ZIP and check its contents')
para('Right-click the ZIP and choose <b>Extract All</b>. Open the extracted folder that contains '
     '<b>START-HERE.txt</b> and <b>TEAM-SETUP.md</b>. Keep all folders together.')
table([
    ['Included item', 'What it is for'],
    ['SafePlace-Pi/', 'Pi source, dependency lists, configuration examples and startup scripts.'],
    ['android/', 'SafePlace-Android-2.3.3-Prototype.apk - the updated Android installer.'],
    ['docs/', 'Fan/motion, microphone and voice guidance.'],
])
step(2, 'Open the online dashboard and pair')
cmd('BROWSER ADDRESS / ANDROID SERVER ADDRESS', URL)
para('Ask Omar for the <b>current dashboard pairing code</b>. Enter it in the browser. '
     'Do not use an old code from a screenshot. Each phone/browser pairs separately.')
note('<b>Before you begin:</b> the Pi needs Raspberry Pi OS, Python 3.10+ and internet access. '
     'Your laptop and Pi must be reachable on the same home network for SSH. Omar\'s PC must be awake '
     'with SafePlace, its local AI/speech services and ngrok running. Your team does not need another ngrok account.')
para('<b>How to copy:</b> select only the command text inside a grey box and copy it. '
     'Boxes say where to run the command. Replace placeholders before running it. '
     'An optional plain-text command list is supplied beside this PDF.', 'small')

# PAGE 2
newpage()
title('Register and reach the Pi', 'Steps 3-4 | Use your own Pi username and home-network address')
step(3, 'Register a unique Raspberry Pi node')
para('In the paired web dashboard choose <b>Home Assistant</b>. Scroll below the chat to '
     '<b>Raspberry Pi and environment</b>. Expand <b>Register a Raspberry Pi</b>. '
     'Enter a unique node ID, for example <b>team-ahmed-pi</b>, then generate its token.')
table([
    ['Value', 'Where it is used'],
    ['Dashboard pairing code', 'Pairs a browser or Android app with Omar\'s host. Ask Omar for the current value.'],
    ['Pi node ID + Pi token', 'Authenticate the Pi agent. Copy the generated Pi token privately once.'],
    ['Ngrok authtoken', 'Belongs to the host account. Your team does not need it.'],
])
para('Use the same node ID in the dashboard and the Pi config. Do not reuse another teammate\'s '
     'node/token or revoke a node belonging to somebody else.')
step(4, 'Find the Pi address, copy the folder and connect')
para('On Raspberry Pi OS, enable SSH if needed using its configuration settings. '
     'In a terminal on the Pi, find its address:')
cmd('RASPBERRY PI TERMINAL', 'hostname -I')
para('Choose the Pi\'s IPv4 address on your home network. In Windows Explorer, open the extracted '
     'folder containing <b>SafePlace-Pi</b>. Click the address bar, type <b>powershell</b> and press Enter. '
     'Edit the first two lines below. The IP is an example, not Omar\'s host address.')
cmd('WINDOWS POWERSHELL - REPLACE THE FIRST TWO VALUES',
    '$PiUser = "YOUR_PI_USERNAME"\n'
    '$PiIp = "192.168.1.50"\n'
    'scp -r .\\SafePlace-Pi "${PiUser}@${PiIp}:~/"\n'
    'ssh "$PiUser@$PiIp"')
para('Use the username created on that Pi; do not assume it is <b>pi</b>. '
     'Check a first-connection host-key prompt against the Pi\'s identity. '
     'If SSH/SCP is unavailable, transfer SafePlace-Pi by USB and work in a Pi terminal instead.', 'small')

# PAGE 3
newpage()
title('Install and configure', 'Steps 5-6 | Run these commands on the Raspberry Pi')
step(5, 'Install the agent dependencies')
cmd('RASPBERRY PI TERMINAL',
    'cd ~/SafePlace-Pi\n'
    'python3 --version\n'
    'sudo apt update\n'
    'sudo apt install -y python3-venv\n'
    'bash raspberry-pi/install-edge.sh')
para('The Python version must be 3.10 or newer. The installer creates <b>.venv</b> and installs '
     'the connection library. It does not enable GPIO outputs. Keep <b>edge/</b> and '
     '<b>raspberry-pi/</b> together. First-time package downloads need internet access.')
step(6, 'Create a private config for a NEW installation')
note('<b>Already have a working Pi installation?</b> Do not run the copy commands below over its config. '
     'Keep its token, actual pins, state directory and calibration. Back it up and merge settings instead.')
cmd('RASPBERRY PI TERMINAL - NEW INSTALLATION ONLY',
    'cp raspberry-pi/edge-config.example.json pi-config.json\n'
    'cp raspberry-pi/demo-readings.example.json demo-readings.json\n'
    'chmod 600 pi-config.json\n'
    'nano pi-config.json')
para('Inside the <b>existing full JSON file</b>, replace only the following connection fields. '
     'Use your exact registered node ID and the separate Pi token. Keep simulation mode for now.')
cmd('CONFIG FIELDS ONLY - NOT A COMPLETE FILE OR A SHELL COMMAND',
    '"server": "https://YOUR-SAFEPLACE-DOMAIN",\n'
    '"node_id": "team-ahmed-pi",\n'
    '"token": "YOUR_SEPARATE_PI_TOKEN",\n'
    '"mode": "simulation"')
para('In nano, save with <b>Ctrl+O</b>, press <b>Enter</b>, then exit with <b>Ctrl+X</b>. '
     'Keep the other fields and JSON commas/braces intact. Check the file syntax:')
cmd('RASPBERRY PI TERMINAL - CHECK JSON SYNTAX', 'python3 -m json.tool pi-config.json > /dev/null')
para('No output means the JSON syntax is valid. This does not verify wiring or the token.', 'small')

# PAGE 4
newpage()
title('Connect before enabling hardware', 'Steps 7-8 | Prove the network connection first')
step(7, 'Start the agent in simulation mode')
cmd('RASPBERRY PI TERMINAL - KEEP THIS RUNNING', 'bash raspberry-pi/start-edge.sh')
para('In the online dashboard, find <b>your node</b>. It should become <b>Online</b>, show '
     '<b>simulation</b> mode and receive fresh timestamps roughly every five seconds. '
     'The default demo temperature is 29 C. Demo values are not real sensor readings.')
para('If it does not connect, check the host URL, exact node ID, separate Pi token, Pi internet '
     'access and system clock. Keep Omar\'s server and ngrok online. Do not create another Pi tunnel.')
note('<b>Optional software command test:</b> coordinate with Omar first. In your simulation node\'s '
     'commissioning panel, use <b>Bind DEMO fan for software testing</b>. Ask <b>Open the fan</b> '
     'and inspect the demo receipt. No physical output should operate. Unbind this demo before '
     'switching that logical fan to a real Pi. Do not replace another team\'s binding.')
step(8, 'Stop, back up and install the hardware drivers')
para('Press <b>Ctrl+C</b> in the running Pi terminal. Then:')
cmd('RASPBERRY PI TERMINAL',
    'cp pi-config.json pi-config.private-backup.json\n'
    'bash raspberry-pi/install-edge.sh --hardware\n'
    'nano pi-config.json')
para('Change <b>mode</b> from <b>simulation</b> to <b>hardware</b>. Configure only the components '
     'actually fitted. Use <b>BCM GPIO numbers</b>, not physical header pin numbers. '
     'The new components\' pins were never supplied, so the example correctly leaves them null.')
para('If your components need I2C or SPI, enable those interfaces for your Pi using its configuration tool:')
cmd('RASPBERRY PI TERMINAL - IF I2C / SPI IS USED', 'sudo raspi-config')
para('Use its interface settings for I2C (ADS1115/ADXL345) and SPI (RC522), then reboot if requested. '
     'Reconnect with SSH and return to <b>~/SafePlace-Pi</b>. Some optional sensor drivers also need '
     'their documented Raspberry Pi OS libraries. Install those for your exact OS/board if a driver reports them missing.', 'small')

# PAGE 5
newpage()
title('Enter your verified hardware settings', 'Finish step 8 | Do not guess GPIO numbers, voltage or polarity')
table([
    ['Component / config', 'What your teammate must verify and enter'],
    ['DHT11 / hardware.dht', 'enabled and its BCM data pin. Readings supply temperature, humidity and local clothing advice.'],
    ['HC-SR501 / hardware.pir', 'enabled, BCM signal pin, active_high and pull_up. Allow the configured warm-up (default 60 seconds).'],
    ['Rain plate / hardware.water', 'Digital controller signal pin, enabled, pull_up and active_high. Verify the signal voltage.'],
    ['Flame / hardware.flame', 'Verified digital signal pin and polarity. A module indication is not a confirmed fire.'],
    ['Fan / hardware.fan', 'Actual control pin and switch type: relay, mosfet or transistor. Verify active_high, power and load rating. ON/OFF only.'],
    ['Servo / hardware.servo', 'Signal pin, suitable supply/common ground, safe open_angle/closed_angle and min_pulse_ms/max_pulse_ms. One mechanism only.'],
    ['RC522 / hardware.rfid', 'SPI, the reader\'s actual reset/default pin mapping and 3.3 V logic. Enroll authorized tags in the dashboard.'],
    ['MQ-5 + ADS1115 + ADXL345', 'Preserve the original calibrated sensor writer. Set legacy_data_dir to its real, fresh telemetry CSV folder.'],
    ['Original LED / buzzer / button', 'Keep original alarm/test wiring. Do not allocate these pins to a new component.'],
])
para('<b>Fan activation:</b> leave <b>control_mode = on_off</b>. After checking the real switch, set '
     '<b>pin</b>, <b>switch_type</b> and <b>active_high</b> correctly. Only when verified, set '
     '<b>electrical_verified</b>, <b>enabled</b> and <b>commissioned</b> to true. Read '
     '<b>docs/FAN_AND_MOTION.md</b> first. Never put a fan motor load directly on GPIO.')
para('<b>Servo activation:</b> set its real pin, power and travel/pulse settings, then enable and '
     'commission it. Inspect I2C/SPI reservations and every GPIO conflict before starting. '
     'Without feedback sensors, software cannot prove fan rotation or door position.')
note('<b>Existing gas/vibration program:</b> its complete calibrated writer was not supplied for this '
     'upgrade. The ZIP cannot reconstruct it. Keep your original program running and point '
     '<b>legacy_data_dir</b> to its compatible logs; otherwise those readings remain unavailable. '
     'The older HARDWARE.md is a reference for the original components, not a complete pin map for the new ones.')

# PAGE 6
newpage()
title('Commission and test the prototype', 'Steps 9-10 | One fan and one servo door; no room names needed')
step(9, 'Start hardware mode and bind the outputs')
cmd('RASPBERRY PI TERMINAL',
    'cd ~/SafePlace-Pi\n'
    'python3 -m json.tool pi-config.json > /dev/null\n'
    'bash raspberry-pi/start-edge.sh')
para('First confirm your node is <b>Online</b>, in <b>hardware</b> mode, with fresh real readings. '
     'Then open that node\'s <b>Commission one physical output</b> section in the web dashboard.')
table([
    ['Dashboard action', 'Expected connection'],
    ['Bind fan', 'The prototype Fan is assigned to this node\'s commissioned fan switching output.'],
    ['Bind door', 'The prototype Door is assigned to this node\'s commissioned servo output.'],
    ['Door lock (alternative role)', 'Use only if the servo is configured for that role instead. Opening requires unlock confirmation.'],
])
para('One servo must not be assigned as independent doors and locks. With several team nodes, '
     'agree with Omar which Pi owns each shared logical output. If needed, select '
     '<b>Use this Pi for legacy gas / vibration monitoring</b> only on the agreed source node.')
step(10, 'Test one command at a time, then test automation')
cmd('TYPE OR SAY THESE REQUESTS - NOT SHELL COMMANDS',
    'Open the fan\n'
    'Close the fan\n'
    'Open the door\n'
    'Close the door\n'
    'Turn off the fan after 15 minutes')
para('Inspect <b>Command history</b> and <b>Schedules</b>. Watch the low-voltage prototype during '
     'the first movement/switch tests. <b>Pi acknowledged</b> means the output command was applied; '
     'it is not measured fan spin or door-position feedback. Unbound outputs stay simulated.')
para('For automatic cooling, enable and save your node\'s rule. Defaults request ON above '
     '<b>28 C</b> and OFF below <b>26 C</b>, after a 15-second hold and with at least 30 seconds '
     'between automatic switches. Manual fan commands create a temporary override. '
     '<b>End manual override and resume rule</b> returns to the approved policy.')
para('Test optional PIR motion rules after its warm-up. No motion does not prove an empty room. '
     'Gas/flame indications block new fan starts; this is comfort cooling, not a gas-response fan.', 'small')

# PAGE 7
newpage()
title('Use the Android app and voice', 'Step 11 | Install the APK from this same ZIP')
step(11, 'Install, pair and select a microphone')
para('<b>1.</b> Copy <b>android/SafePlace-Android-2.3.3-Prototype.apk</b> to each Android phone. '
     'Open it and approve installation when Android asks. Install over the old SafePlace app; '
     'the package name and signing certificate match. Supported minimum: Android 7.0 (API 24).')
para('<b>2.</b> Open SafePlace. Set the server address to:')
cmd('ANDROID APP - SERVER ADDRESS', URL)
para('<b>3.</b> Enter Omar\'s current <b>dashboard pairing code</b> if asked. '
     'The phone does not use the Pi enrollment token. Existing pairing normally remains after an app update.')
para('<b>4.</b> Open <b>Home Assistant</b>, then <b>Voice options</b> (sliders icon). '
     'Under <b>Microphone input</b>, select the phone mic or a connected wired/USB microphone. '
     'Use Refresh microphones after connecting a headset. If unavailable, choose System default.')
para('<b>5.</b> Choose <b>English</b> for English commands or <b>Arabic</b> for Arabic. '
     'Arabic is the default. Tap <b>Record request</b> and allow microphone access. '
     'Check the active input and input-level meter while speaking.')
para('<b>6.</b> Tap <b>Stop &amp; send command</b>. Run command submits automatically. '
     '<b>Transcribe only</b> fills the draft and waits for Send. Check the recognized/corrected words and the receipt. '
     'Use Cancel if you do not want to submit.')
note('<b>Voice behavior:</b> recording is foreground-only, limited to 20 seconds. Reaching the limit '
     'cancels rather than sending a cut-off request. Optional short spoken acknowledgments default off. '
     'Clear common spelling mistakes are repaired; unclear device/action/time wording asks for clarification. '
     'Bluetooth routing depends on what Android exposes and accepts.')
para('<b>Phone alerts:</b> allow notifications and enable the app\'s existing background-monitoring '
     'service if your demonstration needs alerts while locked. Check battery restrictions and sound settings, '
     'then test a notification on that actual phone. Voice recording itself does not run in the background.')
para('<b>Hosting reminder:</b> the app calls the same online SafePlace server. Omar\'s PC must remain '
     'awake and connected with SafePlace, local AI/speech and ngrok running. Your friends need no AI '
     'download and no extra ngrok account. A dashboard link alone cannot operate uncommissioned hardware.')

# PAGE 8
newpage()
title('Keep it running and solve problems', 'Steps 12-13 | Optional Pi service and final checks')
step(12, 'Keep the Pi agent running, or configure auto-start')
para('For the first test, leave the Pi agent terminal open. Closing SSH may stop a foreground '
     'agent. For unattended use, stop it with Ctrl+C, then edit the included systemd example:')
cmd('RASPBERRY PI TERMINAL - OPTIONAL AUTO-START',
    'cd ~/SafePlace-Pi\n'
    'nano raspberry-pi/systemd/safeplace-edge.service.example')
para('Replace <b>YOUR_PI_USER</b> and every example path with the actual account and absolute '
     'installation path. Confirm it with <b>pwd</b>. The sample assumes /home/YOUR_PI_USER/SafePlace-Pi. '
     'After saving, install and start the service:')
cmd('RASPBERRY PI TERMINAL - AFTER EDITING USER AND PATHS',
    'sudo cp ' + chr(92) + '\n'
    '  raspberry-pi/systemd/safeplace-edge.service.example ' + chr(92) + '\n'
    '  /etc/systemd/system/safeplace-edge.service\n'
    'sudo systemctl daemon-reload\n'
    'sudo systemctl enable --now safeplace-edge.service\n'
    'systemctl status safeplace-edge.service --no-pager')
para('Run only one agent for this node/config. To inspect service logs:')
cmd('RASPBERRY PI TERMINAL - PRESS CTRL+C TO EXIT LOG VIEW',
    'journalctl -u safeplace-edge.service -n 30 --no-pager')
step(13, 'Check these if something fails')
table([
    ['Problem', 'First checks'],
    ['Pi stays offline', 'Omar\'s host/ngrok online; Pi internet and clock; exact URL, node ID and Pi token.'],
    ['Online, no movement', 'Hardware mode, correct node binding, enabled + commissioned flags, driver, pin, polarity and power.'],
    ['Readings unavailable', 'Sensor drivers/interfaces, timestamps and original writer\'s legacy_data_dir. Demo readings are not real.'],
    ['Wrong / missing mic', 'Refresh inputs; try System default or wired/USB; select the correct language; repeat a short request.'],
])
para('Keep <b>pi-config.json</b>, private backups and <b>edge-data/</b> private. Cached rules/accepted '
     'Pi timers may continue offline; new remote commands need a connection. Sent/queued is not physical success.', 'small')


def chrome(c, doc):
    c.saveState()
    c.setFillColor(NAVY)
    c.rect(0, A4[1] - 49, A4[0], 49, fill=1, stroke=0)
    c.setFont('Bold', 12)
    c.setFillColor(colors.white)
    c.drawString(44, A4[1] - 31, 'SAFEPLACE')
    c.setFont('Body', 9)
    c.drawRightString(A4[0] - 44, A4[1] - 30, 'TEAM CONNECTION GUIDE  |  2.3.3')
    c.setStrokeColor(LINE)
    c.line(44, 43, A4[0] - 44, 43)
    c.setFillColor(MUTED)
    c.setFont('Body', 8)
    c.drawString(44, 29, 'Copy text from the command boxes. Run it only in the named terminal.')
    c.drawRightString(A4[0] - 44, 29, f'{doc.page}')
    c.restoreState()


doc = SimpleDocTemplate(str(PDF), pagesize=A4, rightMargin=44, leftMargin=44,
                        topMargin=70, bottomMargin=57, title='SafePlace Team Setup 2.3.3',
                        author='SafePlace project', subject='Pi hardware and Android connection steps')
doc.build(story, onFirstPage=chrome, onLaterPages=chrome)
TXT.write_text('SAFEPLACE 2.3.3 - COPYABLE COMMANDS\n'
               'Read the PDF steps before running these. Replace your Pi username, IP, node ID and token.\n\n'
               + '\n\n'.join(label + '\n' + value for label, value in commands) + '\n', encoding='utf-8')
reader = PdfReader(str(PDF))
pages = [p.extract_text() for p in reader.pages]
assert len(pages) == 8, f'Unexpected layout: {len(pages)} pages'
combined = '\n'.join(pages)
for label, value in commands:
    for line in value.splitlines():
        if line.strip():
            assert line.strip() in combined, f'Command cannot be extracted: {line}'
assert not reader.is_encrypted
for filename in [PDF, TXT]:
    shutil.copy2(filename, Path('C:/Users/USER/Downloads') / filename.name)
shutil.copy2(PDF, ROOT.parent / 'SafePlace-Home-Downloads' / PDF.name)
(OUT / 'verification.json').write_text(json.dumps({'pages':len(pages),'command_boxes':len(commands),
    'text_extraction_checked':True,'encrypted':False,'pdf':str(PDF)}, indent=2))
print(f'Created {len(pages)} pages with {len(commands)} selectable command boxes.')
print(PDF)

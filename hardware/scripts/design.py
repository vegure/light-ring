"""Single source of truth for the light-ring board: parts, nets and placement.

Positions are front-view millimetres, origin at the PCB centre, +x to 3 o'clock,
+y to 12 o'clock (same frame as docs/system-design.md).
"""
import math

PCB_RADIUS = 37.0
# (radius, led count, first angle in degrees), chain order, counter-clockwise
RINGS = [(34.0, 36, 5.0), (24.0, 24, 0.0), (15.0, 16, 0.0)]
MAG_POS = (-29.5, 0.0)
SCREWS = [(28.5 * math.cos(math.radians(a)), 28.5 * math.sin(math.radians(a))) for a in (50, 130, 230, 310)]
MIC_PORT = (28.5 * math.cos(math.radians(250)), 28.5 * math.sin(math.radians(250)))
USB_FRONT_R = 38.5


def polar(r, deg):
    return (r * math.cos(math.radians(deg)), r * math.sin(math.radians(deg)))


PARTS = []


def add(ref, value, sym, fp, nets, pos=None, side='B', rot=0, lcsc='', dnp=False, note=''):
    PARTS.append(dict(ref=ref, value=value, sym=sym, fp=fp, nets=nets, pos=pos, side=side,
                      rot=rot, lcsc=lcsc, dnp=dnp, note=note))


R0402 = 'Resistor_SMD:R_0402_1005Metric'
R1206 = 'Resistor_SMD:R_1206_3216Metric'
C0402 = 'Capacitor_SMD:C_0402_1005Metric'
C0603 = 'Capacitor_SMD:C_0603_1608Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
SOT23 = 'Package_TO_SOT_SMD:SOT-23'
SOT236 = 'Package_TO_SOT_SMD:SOT-23-6'
TPD = 'TestPoint:TestPoint_Pad_D1.5mm'
TPS = 'TestPoint:TestPoint_Pad_2.0x2.0mm'


def R(ref, val, a, b, pos, fp=R0402, **kw):
    add(ref, val, 'Device:R', fp, {'1': a, '2': b}, pos, **kw)


def C(ref, val, a, pos, b='GND', fp=C0402, **kw):
    add(ref, val, 'Device:C', fp, {'1': a, '2': b}, pos, **kw)


def TP(ref, net, pos, value=None, fp=TPD, **kw):
    add(ref, value or net, 'Connector:TestPoint', fp, {'1': net}, pos, **kw)


# ---- USB input ----
usb = {p: 'GND' for p in ('A1', 'A12', 'B1', 'B12', 'SH')}
usb.update({p: 'VBUS' for p in ('A4', 'A9', 'B4', 'B9')})
usb.update({'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DM', 'B7': 'USB_DM',
            'A8': None, 'B8': None})
add('J1', 'TYPE-C-31-M-12', 'Connector:USB_C_Receptacle_USB2.0_16P',
    'light-ring:USB_C_Receptacle_HRO_TYPE-C-31-M-12_BoardEdge', usb, (0, -34.65), lcsc='C165948')
add('U1', 'USBLC6-2SC6', 'Power_Protection:USBLC6-2SC6', SOT236,
    {'1': 'USB_DP', '6': 'USB_DP', '3': 'USB_DM', '4': 'USB_DM', '2': 'GND', '5': 'VBUS'},
    (0, -27.2), lcsc='C2827654')
add('D1', 'SMF5.0A', 'Device:D_Zener', 'Diode_SMD:D_SMF', {'1': 'VBUS', '2': 'GND'}, (-4.3, -28.0),
    lcsc='C19077497')
R('R1', '5.1k', 'CC1', 'GND', (3.0, -27.8), rot=90)
R('R2', '5.1k', 'CC2', 'GND', (4.6, -27.8), rot=90)

# ---- charger / power path ----
add('U2', 'BQ24074RGTR', 'Battery_Management:BQ24074RGT',
    'Package_DFN_QFN:VQFN-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm',
    {'1': 'TS', '2': 'VBAT', '3': 'VBAT', '4': 'GND', '5': 'CHG_EN2', '6': 'CHG_EN1', '7': 'PGOOD', '8': 'GND',
     '9': 'CHG_STAT', '10': 'VSYS', '11': 'VSYS', '12': 'ILIM', '13': 'VBUS', '14': None, '15': None,
     '16': 'ISET', '17': 'GND'}, (10.0, -24.0), lcsc='C54313')
C('C1', '4.7uF/25V', 'VBUS', (6.4, -22.8), fp=C0603)
C('C2', '10uF', 'VBAT', (6.4, -25.2), fp=C0603)
C('C3', '4.7uF', 'VSYS', (13.6, -22.8), fp=C0603)
R('R3', '1.2k 1%', 'ILIM', 'GND', (11.4, -27.2), rot=90)
R('R4', '2.2k 1%', 'ISET', 'GND', (9.8, -27.2), rot=90)
R('R5', '10k 1%', 'TS', 'GND', (13.4, -25.2), dnp=True, note='DNP: fixed resistor bypasses cell temperature sensing')
R('R6', '100k', '+3V3', 'CHG_EN1', (8.0, -20.3))
R('R7', '100k', 'CHG_EN2', 'GND', (10.2, -20.3))
R('R8', '100k', '+3V3', 'CHG_STAT', (12.4, -20.3))
R('R9', '100k', '+3V3', 'PGOOD', (14.4, -20.3), rot=90)

# ---- battery and protection ----
TP('J2', 'VBAT', (3.2, -20.0), value='BAT+', fp=TPS)
TP('J3', 'BATN', (6.0, -18.6), value='BAT-', fp=TPS)
TP('J4', 'TS', (0.2, -20.0), value='NTC_A', fp=TPS)
TP('J5', 'GND', (-2.8, -20.0), value='NTC_B', fp=TPS)
add('U3', 'DW01A', 'Battery_Management:DW01A', SOT236,
    {'1': 'PROT_OD', '2': 'PROT_CS', '3': 'PROT_OC', '4': None, '5': 'PROT_VCC', '6': 'BATN'},
    (2.6, -24.0), lcsc='C351410')
add('Q1', 'FS8205A', 'light-ring:FS8205A', SOT236,
    {'1': 'BATN', '2': 'PROT_D', '3': 'GND', '4': 'PROT_OC', '5': 'PROT_D', '6': 'PROT_OD'},
    (-1.8, -23.8), lcsc='C2830320')
R('R10', '100', 'VBAT', 'PROT_VCC', (5.0, -23.0), rot=90)
C('C4', '100nF', 'PROT_VCC', (5.0, -25.4), b='BATN', rot=90)
R('R11', '1k', 'PROT_CS', 'GND', (0.4, -24.6), rot=90)

# ---- fuel gauge (optional) ----
add('U11', 'MAX17048G+T10', 'light-ring:MAX17048',
    'Package_DFN_QFN:TDFN-8-1EP_2x2mm_P0.5mm_EP0.8x1.2mm',
    {'1': 'GND', '2': 'VBAT', '3': 'VBAT', '4': 'GND', '5': None, '6': 'GND', '7': 'I2C_SCL', '8': 'I2C_SDA',
     '9': 'GND'}, (-6.6, -20.6), lcsc='C2682616', dnp=True)
C('C5', '100nF', 'VBAT', (-9.2, -20.6), rot=90, dnp=True)

# ---- 3V3 LDO ----
add('U4', 'TLV75733PDBVR', 'Regulator_Linear:TLV75733PDBV', 'Package_TO_SOT_SMD:SOT-23-5',
    {'1': 'VSYS', '2': 'GND', '3': 'VSYS', '4': None, '5': '+3V3'}, (-18.5, -27.6), lcsc='C485517')
C('C6', '1uF', 'VSYS', (-15.8, -28.0), rot=90)
C('C7', '10uF', '+3V3', (-21.4, -27.6), fp=C0603, rot=90)

# ---- LED supply switch ----
add('Q2', 'AO3401A', 'Transistor_FET:AO3401A', SOT23, {'1': 'LEDSW_G', '2': 'VSYS', '3': 'VLED_SW'},
    (18.0, -27.6), lcsc='C15127')
add('Q3', '2N7002', 'Transistor_FET:2N7002', SOT23, {'1': 'LED_EN', '2': 'GND', '3': 'LEDSW_D'},
    (22.2, -25.2), lcsc='C8545')
R('R12', '100k', 'VSYS', 'LEDSW_G', (18.0, -30.3))
C('C8', '100nF', 'VSYS', (18.0, -31.8), b='LEDSW_G')
R('R13', '10k', 'LEDSW_G', 'LEDSW_D', (21.2, -28.3), rot=90)
R('R14', '100k', 'LED_EN', 'GND', (23.4, -27.8), rot=90)
R('R15', '0R', 'VLED_SW', 'VLED', (14.4, -30.4), fp=R1206, note='battery-direct')
for i, p in enumerate([(-23.5, 19.5), (28.6, 13.4), (-12.6, -31.8)]):
    C('C%d' % (9 + i), '10uF', 'VLED', p, fp=C0805)

# ---- 5 V boost (not fitted) ----
add('U12', 'TPS61023DRLR', 'light-ring:TPS61023', 'Package_TO_SOT_SMD:SOT-563',
    {'1': 'BOOST_FB', '2': 'LED_EN', '3': 'VSYS', '4': 'GND', '5': 'BOOST_SW', '6': 'V5'},
    (24.4, -18.6), lcsc='C919459', dnp=True)
add('L1', '1uH', 'Device:L', 'Inductor_SMD:L_Sunlord_SWPA4018S', {'1': 'VSYS', '2': 'BOOST_SW'},
    (29.0, -18.8), dnp=True)
C('C12', '10uF', 'VSYS', (24.4, -20.9), fp=C0603, dnp=True)
C('C13', '22uF', 'V5', (26.8, -22.8), fp=C0805, dnp=True, rot=90)
C('C14', '22uF', 'V5', (24.0, -22.8), fp=C0805, dnp=True)
R('R16', '732k 1%', 'V5', 'BOOST_FB', (21.8, -18.0), dnp=True)
R('R17', '100k 1%', 'BOOST_FB', 'GND', (21.8, -19.6), dnp=True)
R('R18', '0R', 'V5', 'VLED', (12.6, -33.0), fp=R1206, dnp=True, note='5 V option; never fit together with R15')

# ---- data buffer ----
add('U5', 'SN74LV1T34DCKR', 'Logic_LevelTranslator:SN74LV1T34DCK', 'Package_TO_SOT_SMD:SOT-353_SC-70-5',
    {'1': None, '2': 'LED_DATA', '3': 'GND', '4': 'BUF_Y', '5': 'VLED'}, (15.4, -27.0), lcsc='C78541')
C('C15', '100nF', 'VLED', (15.4, -24.9))
R('R19', '100k', 'LED_DATA', 'GND', (13.2, -27.6), rot=90)
R('R20', '100', 'BUF_Y', 'LED_D0', (15.4, -28.8))

# ---- MCU ----
esp = {str(n): 'GND' for n in [1, 2, 42, 43] + list(range(46, 66))}
io = {0: 'BOOT', 1: 'VBAT_SENSE', 2: 'CC1', 4: 'CC2', 5: 'FSR_ADC', 6: 'NTC_ADC', 7: 'KEY_MAIN',
      8: 'TOUCH1', 9: 'TOUCH2', 10: 'LED_DATA', 11: 'LED_EN', 12: 'I2S_SCK', 13: 'I2S_WS', 14: 'I2S_SD',
      15: 'I2C_SDA', 16: 'I2C_SCL', 17: 'IMU_INT1', 18: 'CHG_STAT'}
esp.update({str(n + 4): net for n, net in io.items()})
esp.update({'3': '+3V3', '7': None, '23': 'USB_DM', '24': 'USB_DP', '25': 'PGOOD', '26': None,
            '27': 'EXP47_M', '28': 'CHG_EN1', '29': 'CHG_EN2', '30': 'EXP48_M', '31': 'HAPTIC',
            '32': 'EXP36_M', '33': 'EXP37_M', '34': 'EXP38_M', '35': None, '36': None, '37': None, '38': None,
            '39': 'U0TXD', '40': 'U0RXD', '41': None, '44': None, '45': 'ESP_EN'})
add('U6', 'ESP32-S3-MINI-1U-N8', 'RF_Module:ESP32-S3-MINI-1U', 'RF_Module:ESP32-S2-MINI-1U', esp,
    (0, 27.0), lcsc='C2980299')
C('C16', '10uF', '+3V3', (9.8, 31.4), fp=C0603)
C('C17', '100nF', '+3V3', (9.6, 29.8))
R('R21', '10k', '+3V3', 'ESP_EN', (-10.2, 32.2))
C('C18', '1uF', 'ESP_EN', (-10.2, 30.6))
R('R22', '2.7k', '+3V3', 'I2C_SDA', (10.0, 21.8))
R('R23', '2.7k', '+3V3', 'I2C_SCL', (10.0, 20.2))
R('R24', '1M 1%', 'VBAT', 'VBAT_SENSE', (10.0, 27.6))
R('R25', '1M 1%', 'VBAT_SENSE', 'GND', (10.0, 26.2))
C('C19', '100nF', 'VBAT_SENSE', (10.0, 24.8))
R('R26', '100k', '+3V3', 'KEY_MAIN', (10.0, 23.4))
TP('TP1', 'U0TXD', (-12.0, 28.4))
TP('TP2', 'U0RXD', (-12.0, 26.2))
TP('TP3', 'BOOT', (-12.0, 24.0))
TP('TP4', 'ESP_EN', (-12.6, 33.0))
TP('TP5', 'GND', (-12.0, 21.8))

# ---- board NTC ----
add('RT1', 'NCP15XH103F03RC', 'Device:Thermistor_NTC', R0402, {'1': 'NTC_ADC', '2': 'GND'}, (27.6, 6.6),
    lcsc='C77131')
R('R27', '10k 1%', '+3V3', 'NTC_ADC', (27.6, 8.2))
C('C20', '100nF', 'NTC_ADC', (27.6, 9.8))

# ---- user inputs / haptic ----
add('SW1', 'TS-1187A-B-A-B', 'Switch:SW_Push', 'Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A',
    {'1': 'KEY_MAIN', '2': 'GND'}, (0, 0), side='F', lcsc='C318884')
TP('J6', '+3V3', (-12.0, -18.8), value='FSR_A', dnp=True)
TP('J7', 'FSR_ADC', (-14.4, -18.8), value='FSR_B', dnp=True)
R('R28', '10k', 'FSR_ADC', 'GND', (-13.2, -21.2))
TP('J8', 'TOUCH1', (-29.4, 10.6), value='TOUCH1')
TP('J9', 'TOUCH2', (-29.4, 13.0), value='TOUCH2')
add('Q4', '2N7002', 'Transistor_FET:2N7002', SOT23, {'1': 'HAPTIC', '2': 'GND', '3': 'MOTOR_N'},
    (15.6, -18.2), lcsc='C8545', dnp=True)
add('D2', '1N4148W', 'Device:D', 'Diode_SMD:D_SOD-123F', {'1': 'VSYS', '2': 'MOTOR_N'}, (19.2, -17.8), dnp=True)
R('R29', '100k', 'HAPTIC', 'GND', (12.8, -18.0))
TP('J10', 'VSYS', (7.4, -32.6), value='MOTOR+', fp=TPS)
TP('J11', 'MOTOR_N', (10.0, -32.6), value='MOTOR-', fp=TPS)

# ---- microphone ----
add('U7', 'ICS-43434', 'Sensor_Audio:ICS-43434', 'Sensor_Audio:InvenSense_ICS-43434-6_3.5x2.65mm',
    {'1': 'I2S_WS', '2': 'GND', '3': 'GND', '4': 'I2S_SCK', '5': '+3V3', '6': 'I2S_SD'}, MIC_PORT,
    lcsc='C5656610')
C('C21', '100nF', '+3V3', (-12.6, -26.2), rot=90)
R('R30', '100k', 'I2S_SD', 'GND', (-6.9, -26.2), rot=90)

# ---- IMU, magnetometer, light sensor ----
add('U8', 'LSM6DS3TR-C', 'light-ring:LSM6DS3TR-C_I2C_Mode1', 'Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y',
    {'1': 'GND', '2': 'GND', '3': 'GND', '4': 'IMU_INT1', '5': '+3V3', '6': 'GND', '7': 'GND', '8': '+3V3',
     '9': 'IMU_INT2', '10': None, '11': None, '12': '+3V3', '13': 'I2C_SCL', '14': 'I2C_SDA'},
    (31.0, 0.0), lcsc='C967633')
C('C22', '100nF', '+3V3', (31.0, 2.7))
C('C23', '100nF', '+3V3', (31.0, -2.7))
TP('TP6', 'IMU_INT2', (28.4, 3.6))
add('U9', 'MMC5603NJ', 'light-ring:MMC5603NJ', 'light-ring:MMC5603NJ_WLP4',
    {'A1': 'GND', 'A2': 'I2C_SCL', 'B1': '+3V3', 'B2': 'I2C_SDA'}, MAG_POS, lcsc='C404328')
C('C24', '2.2uF', '+3V3', (-29.5, 1.6))
add('U10', 'LTR-303ALS-01', 'Sensor_Optical:LTR-303ALS-01', 'OptoDevice:Lite-On_LTR-303ALS-01',
    {'1': '+3V3', '2': None, '3': 'GND', '4': 'I2C_SCL', '5': None, '6': 'I2C_SDA'}, (0, 28.2), side='F',
    lcsc='C364577', dnp=True)
C('C25', '100nF', '+3V3', (2.6, 28.2), side='F', rot=90, dnp=True)

# ---- expansion pads ----
exp_nets = ['+3V3', 'GND', 'I2C_SDA', 'I2C_SCL', 'EXP36', 'EXP37', 'EXP38', 'EXP47', 'EXP48', 'VSYS']
add('J12', 'EXP 2x5', 'light-ring:ExpPads_2x5', 'light-ring:ExpPads_2x5_P2.0mm',
    {str(i + 1): n for i, n in enumerate(exp_nets)}, (30.0, -10.0))
for i, n in enumerate(['36', '37', '38', '47', '48']):
    R('R%d' % (31 + i), '100', 'EXP%s_M' % n, 'EXP' + n, (27.0, -6.0 - 2.0 * i))

# ---- power test points ----
for ref, net, pos in [('TP7', '+3V3', (-24.0, -20.0)), ('TP8', 'VSYS', (-26.6, -17.8)),
                      ('TP9', 'VBUS', (-7.6, -31.2)), ('TP10', 'VBAT', (-22.4, -23.2)),
                      ('TP11', 'VLED', (-25.4, -22.4)), ('TP12', 'GND', (-13.6, -23.6))]:
    TP(ref, net, pos)

for i, pos in enumerate(SCREWS):
    add('H%d' % (i + 1), 'M2', 'Mechanical:MountingHole', 'MountingHole:MountingHole_2.2mm_M2', {}, pos, side='F')

# ---- LED rings ----
LEDS = []  # (chain index, radius, angle, pitch in degrees)
for radius, count, start in RINGS:
    step = 360.0 / count
    for k in range(count):
        LEDS.append((len(LEDS), radius, (start + k * step) % 360, step))
for i, radius, ang, step in LEDS:
    din = 'LED_D%d' % i
    dout = 'LED_D%d' % (i + 1) if i < len(LEDS) - 1 else None
    # The two LEDs over the USB shell slots need shorter silkscreen marks.
    led_fp = ('light-ring:LED_WS2812B-2020_PLCC4_2.0x2.0mm_USB_Clearance' if 101 + i in (127, 128)
              else 'LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm')
    add('D%d' % (101 + i), 'WS2812B-2020-V6', 'LED:WS2812B-2020',
        led_fp, {'1': dout, '2': 'GND', '3': din, '4': 'VLED'},
        polar(radius, ang), side='F', rot=ang - 90, lcsc='C52917434')
    C('C%d' % (101 + i), '100nF', 'VLED', polar(radius, ang - step / 2), side='F', rot=ang - step / 2 - 180)

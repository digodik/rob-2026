# Курсова: місія 3 (довезти вантаж A -> B), середовище 2, ускладнення 1 (ліміт 90 с)
# Робот Gears "Single Sensor Line Follower", карта kursova/scena/custom_world.json
# Керування: одометрія (енкодери коліс + гіроскоп) і ультразвук.
# GPS НЕ бере участі в керуванні, тільки лінійка для перевірки критерію.

from ev3dev2.motor import MoveTank, LargeMotor, OUTPUT_A, OUTPUT_B, SpeedPercent
from ev3dev2.sensor import INPUT_2, INPUT_3, INPUT_4
from ev3dev2.sensor.lego import UltrasonicSensor, GyroSensor
from ev3dev2.sensor.virtual import GPSSensor
import time, math

ALGORYTM = 1          # 1 = прямо на B з об'їздом, 2 = маршрут по точках

tank = MoveTank(OUTPUT_A, OUTPUT_B)
koleso_l = LargeMotor(OUTPUT_A)
koleso_p = LargeMotor(OUTPUT_B)
ultra = UltrasonicSensor(INPUT_2)
gyro = GyroSensor(INPUT_3)
gps = GPSSensor(INPUT_4)
time.sleep(0.5)

# ---- параметри ----
LIMIT = 90            # с, ускладнення 1
SHVYDKIST = 50        # % базова швидкість
KP = 1.5              # П-регулятор курсу (%/градус)
SM_NA_GRADUS = math.pi * 5.6 / 360   # см на 1 градус оберту колеса
B = (230, 230)        # центр зони B
TOCHNIST = 20         # см, вважаємо що доїхали до точки
PERESHKODA = 40       # см, ультразвук бачить куб ближче -> об'їзд
KUBY = [(0, 0), (-160, -100), (-100, -160), (90, -40), (-40, 90), (150, 100)]

# ---- одометрія ----
x, y = -250.0, -250.0     # старт A, робот дивиться на північ (+y)
kurs0 = gyro.angle
pop_l = koleso_l.position
pop_p = koleso_p.position


def kurs():
    return gyro.angle - kurs0    # градуси, за годинниковою: 0 = північ, 90 = схід


proyikhav = 0.0           # см від входу в стан (для об'їзду)


def odometriya():
    global x, y, pop_l, pop_p, proyikhav
    l = koleso_l.position
    p = koleso_p.position
    s = ((l - pop_l) + (p - pop_p)) / 2 * SM_NA_GRADUS
    pop_l, pop_p = l, p
    k = math.radians(kurs())
    x += s * math.sin(k)
    y += s * math.cos(k)
    proyikhav += s


def kut_do(tx, ty):
    return math.degrees(math.atan2(tx - x, ty - y))


def poh(kut):               # похибка курсу в межах -180..180
    return (kut - kurs() + 180) % 360 - 180


def yikhaty(kut, shv):      # П-регулятор курсу
    u = KP * poh(kut)
    u = max(-shv, min(shv, u))
    l = max(-100, min(100, shv + u))     # Gears не приймає більше 100 %
    p = max(-100, min(100, shv - u))
    tank.on(SpeedPercent(l), SpeedPercent(p))


# ---- контроль критерію через GPS (лінійка) ----
min_do_kuba = 999


def do_kuba():
    gx, gy = gps.x, gps.y
    m = 999
    for kx, ky in KUBY:
        dx = max(abs(gx - kx) - 15, 0)
        dy = max(abs(gy - ky) - 15, 0)
        m = min(m, math.sqrt(dx * dx + dy * dy))
    return m


# ---- автомат станів ----
if ALGORYTM == 1:
    tochky = [B]
else:
    tochky = [(-250, 200), (230, 200), B]
nomer = 0
stan = "rukh"
t0 = time.time()
vkhid = t0
MAX_CHAS = {"rukh": 60, "vidvorot": 4, "povz": 5, "vidnovlennya": 2}
OBIZD_SM = 45         # см, скільки їхати повз куб
obizd_kurs = 0


def perekhid(novyi):
    global stan, vkhid, proyikhav
    print("%.1f с: %s -> %s  (x=%d y=%d)" % (time.time() - t0, stan, novyi, int(x), int(y)))
    stan = novyi
    vkhid = time.time()
    proyikhav = 0.0


while stan != "gotovo":
    odometriya()
    t = time.time() - t0
    v_stani = time.time() - vkhid
    min_do_kuba = min(min_do_kuba, do_kuba())
    tx, ty = tochky[nomer]

    if stan == "rukh":
        if math.hypot(tx - x, ty - y) < TOCHNIST:
            nomer += 1
            if nomer == len(tochky):
                tank.off()
                perekhid("gotovo")
                continue
            print("%.1f с: точка %d досягнута" % (t, nomer))
        elif ALGORYTM == 1 and ultra.distance_centimeters < PERESHKODA:
            perekhid("vidvorot")
        else:
            yikhaty(kut_do(tx, ty), SHVYDKIST)

    elif stan == "vidvorot":        # крутимось вправо на місці, поки куб не зникне з ультразвуку
        tank.on(SpeedPercent(30), SpeedPercent(-30))
        if ultra.distance_centimeters > PERESHKODA + 30:
            obizd_kurs = kurs() + 15     # ще 15 градусів запасу на ширину робота
            perekhid("povz")

    elif stan == "povz":            # їдемо повз куб прямо OBIZD_SM см
        yikhaty(obizd_kurs, SHVYDKIST)
        if proyikhav > OBIZD_SM:
            perekhid("rukh")

    elif stan == "vidnovlennya":    # назад і знову спроба
        tank.on(SpeedPercent(-30), SpeedPercent(-30))
        if v_stani > 1:
            perekhid("rukh")

    if stan in MAX_CHAS and time.time() - vkhid > MAX_CHAS[stan]:
        print("таймаут стану", stan)
        perekhid("vidnovlennya")

    if t > LIMIT:
        print("ліміт %d с вийшов у стані %s" % (LIMIT, stan))
        tank.off()
        break
    time.sleep(0.02)

tank.off()
chas = time.time() - t0
v_zoni = abs(gps.x - B[0]) <= 45 and abs(gps.y - B[1]) <= 45
print("---- ПІДСУМОК ----")
print("алгоритм", ALGORYTM, "| час %.1f с" % chas)
print("одометрія: x=%d y=%d" % (int(x), int(y)))
print("GPS:       x=%d y=%d" % (int(gps.x), int(gps.y)))
print("розбіжність одометрії: %d см" % int(math.hypot(gps.x - x, gps.y - y)))
print("у зоні B:", v_zoni, "| мін. відстань до куба: %d см" % int(min_do_kuba))
uspikh = v_zoni and chas <= LIMIT and min_do_kuba > 8
print("УСПІХ" if uspikh else "ПРОВАЛ")

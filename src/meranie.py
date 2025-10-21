import datetime     # na vytvaranie datomuvych objektov a pracovanie s nimi
import logging      # na logovanie chodu programu
import serial       # na komunikovanie so seriovym portom, na ktory je senzor pripojeny
import RPi.GPIO     # na ovladanie GPIO pinov
import time         # na pozastavenie chodu programu
import os           # na vymazanie suborov a overenie ich existencie
import pymssql      # na komunikaciu s MS SQL databazou

# cesty k suborom
prevInstanceFile = "/var/ram/prevInstance.txt"
measurementsFile = "/var/ram/measurements.txt"
loggingFile = "/var/ram/logging.txt"
bufferFile = "/var/ram/buffer.txt"

# vytvaranie premennych

prevMeasurements = []   # pole pre poslednych 30 nameranych hodnot
prevExists = False      # ci existuje subor s predoslymi premennymi
avgPrev = 0             # pociatocna hodnota pre priemer aby v pripade absencie hodnot program nepadol
prevTwoFive = 0         # pociatocna hodnota pre predchadzajuce meranie...
isFull = False          # ci je zaznam o prave desiatich poslednych hodnotach

# nastavenia pre cinnost merania
pmMaxTwoFive = 800      # maximalna hodnota PM2.5
pmMaxTen = 900          # maximalna hodnota PM10        ak su prekrocene, hodnota sa berie ako zle nemarana
isNight = False         # ci je noc, resp. ci sa ma senzor merat
asleep = False          # ci bol senzor pri poslednom spusteni vypnuty

# nastavenia pre alarm
alarmSens = 7           # pevna hodnota, o ktoru ked stupne aktualna hodnota oproti poslednej sa vyhodnoti alarm
alarm = False           # pociatocna hodnota
prevAlarm = False       # -||-
pmBeforeAlarm = 0       # -||-
alarmCount = 0          # -||-
beepEndTime = 21        # hodina, od ktorej bzuciak nema pipat

# GPIO nastavenia
redPin = 24             # nastavenie cisla GPIO pinu pre jednotlive suciastky
yellowPin = 18
greenPin = 4
buzzerPin = 21
smokingPin = 25

RPi.GPIO.setwarnings(False)             # odstrani warning v konzole
RPi.GPIO.setmode(RPi.GPIO.BCM)          # sposob cislovania gpio pinov
RPi.GPIO.setup(redPin, RPi.GPIO.OUT)    # nastavenie pinov ako vystupnych
RPi.GPIO.setup(yellowPin, RPi.GPIO.OUT)
RPi.GPIO.setup(greenPin, RPi.GPIO.OUT)
RPi.GPIO.setup(buzzerPin, RPi.GPIO.OUT)
RPi.GPIO.setup(smokingPin, RPi.GPIO.OUT)

# prihlasovacie pre spojenie s MS SQL databazou
msSqlServer = 'martinbsqlserver.database.windows.net'
msSqlUser = 'sqladmin@martinbsqlserver'
msSqlPassword = 'AGYE+Pyv@BU>'
msSqlDatabaseName = 'meranie'

# nastavenie logovacieho levelu
#loggingLevel = logging.DEBUG
#loggingLevel = logging.INFO
loggingLevel = logging.WARNING
#loggingLevel = logging.ERROR
# subor a format logovania
logging.basicConfig(filename = loggingFile, level = loggingLevel, format = '%(levelname)s - %(message)s')

# custom funkcia pre uhladnenie programu
def wait(seconds):
    time.sleep(seconds) # pozastavi program na urcity pocet sekund

# vytvori a vrati datetime obejkt s aktualnym casom v spravnom formate a zisti ci je noc
def getDate():
    global isNight # globalna premenna aby sa dala pouzit mimo funkcie
    
    dateTime = datetime.datetime.strptime(datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "%Y-%m-%d %H:%M:%S") # konvertovat datetime objekt na string na datetime objekt, aby bol v spravnom formate 
    if(dateTime.hour >= 21 or dateTime.hour <= 6): # ci je noc                                                          pre databazu a tiez bez tisicin sekudny 
        isNight = True
    return dateTime # vrati datetime obejkt s aktualnym casom

def readFromFile(path, mode):
    global readFile                     # globalna premenna aby sa dala pouzit mimo funkcie
    
    openedFile = open(path, mode)       # otvori subor v urcenom mode
    readFile = openedFile.readlines()   # do pola readFile vlozi obsah z kazdeho riadku v subore   
    openedFile.close()                  # zatvori subor

def writeToFile(path, mode, data):
    openedFile = open(path, mode)
    for each in data:
        openedFile.write(str(each) + "\n")

# zisti pocet riadkov v subore
def getLines(path):
    openedFile = open(path, "r")        # otvori subor v urcenom mode
    lines = 0
    for line in openedFile:             # pre kazdy riadok
        if line != "\n":                # ktory nie je prazdy
            lines += 1                  # zvysi pocet riadkov o jedna
    openedFile.close()                  # zatvori subor

    return lines                        # vrati pocet riadkov

# vypnutie ventilatora a diody na senzore
def sensorSleep():
    global asleep                       # globalna premenna aby sa dala pouzit mimo funkcie

    serialConnection = serial.Serial('/dev/ttyUSB0')
    sleepBytes = [b'\xaa',              # 19B kod na vypnutie senzora
        b'\xb4', b'\x06',b'\x01', 
        b'\x00', b'\x00',b'\x00', 
        b'\x00', b'\x00', b'\x00', 
        b'\x00', b'\x00', b'\x00', 
        b'\x00', b'\x00', b'\xff', 
        b'\xff', b'\x05', b'\xab']

    print("Uspavam senzor...")

    for each in sleepBytes:             # kazdy clen pola posle cez seriove spojenie na senzor
        serialConnection.write(each)

    asleep = True                       # informaciu o uspati ulozi do premennej

# zapnutie ventilatora a diody na senzore
def sensorWake():
    global asleep                       # globalna premenna aby sa dala pouzit mimo funkcie

    serialConnection = serial.Serial('/dev/ttyUSB0')
    wakeBytes = [b'\xaa',
        b'\xb4', b'\x06', b'\x01',      # 19B kod na zapnutie senzora
        b'\x01', b'\x00', b'\x00',
        b'\x00', b'\x00', b'\x00',
        b'\x00', b'\x00', b'\x00',
        b'\x00', b'\x00', b'\xff',
        b'\xff', b'\x06', b'\xab']

    print("Zobudzam senzor...")

    for each in wakeBytes:              # kazdy clen pola posle cez seriove spojenie na senzor
        serialConnection.write(each)

    asleep = False                      # informaciu o prebudeni ulozi do premennej
    wait(25)                            # pocka 25s na prebudenie senzora aby hodnoty boli presne
    serialConnection.flushInput()       # vymazanie hodnot na senzore, po prebudeni tam totiz byvaju hodnoty 26.2 a 0.1
    print("Senzor by mal byt zobudeny\n")

# nacitanie hodnot zo senzora
def sensorRead():
    global serialConnection
    serialConnection = serial.Serial('/dev/ttyUSB0') # vytvorenie spojenia so seriovym portom /dev/ttyUSB0
    global measurementTime              # globalne premenne aby sa dali pouzit mimo funkcie
    global pmTen 
    global pmTwoFive 

    if(asleep == True):                 # ak je senzor uspaty je potrebne ho zobudit
        sensorWake()

    measurementTime = str(getDate())    # ulozenie casu merania

    dataArray = []
    for i in range(0, 10):
        dataArray.append(serialConnection.read()) # vlozenie citanych 10B zo senzora do pola 

    pmTwoFive = int.from_bytes(b''.join(dataArray[2:4]), byteorder='little') / 10   # spojenie prvkov pola do cisla 
    pmTen = int.from_bytes(b''.join(dataArray[4:6]), byteorder='little') / 10
    print("Namerane hodnoty: PM2.5: " + str(pmTwoFive) + ", PM10: " + str(pmTen))
    print("Cas merania: " + measurementTime + "\n")

    if(isNight == True):                # nech sa senzor uspi ak je noc
        sensorSleep()

# pipanie bzuciaka
def alarmBuzzer():
    beepTime = getDate()        # zisti aktualny cas
    if(beepTime.weekday() < 5): # ak je vikend nech pipa az od neskorsej hodiny
        beepStartTime = 8
    else:
        beepStartTime = 10

    if(beepTime.hour >= beepStartTime and beepTime.hour < beepEndTime):
        for i in range(0, 3):
            RPi.GPIO.output(buzzerPin,RPi.GPIO.HIGH) # pipnutia...
            wait(0.17)
            RPi.GPIO.output(buzzerPin,RPi.GPIO.LOW) # pipnutia...
            wait(0.17)
            RPi.GPIO.output(buzzerPin,RPi.GPIO.HIGH) # pipnutia...
            wait(0.17)
            RPi.GPIO.output(buzzerPin,RPi.GPIO.LOW)
            wait(1)
    
def ledOn():
    RPi.GPIO.output(redPin, RPi.GPIO.LOW)       # vypnutie LEDiek aby ich nesvietilo viac naraz
    RPi.GPIO.output(yellowPin, RPi.GPIO.LOW)
    RPi.GPIO.output(greenPin, RPi.GPIO.LOW)
    RPi.GPIO.output(smokingPin, RPi.GPIO.LOW)
    
    if(pmTen <= 25 and pmTwoFive <= 12.5):      # rozsvietenie LEDiek roznych farieb podla nameranych a vyhodnotenych hodnot
        RPi.GPIO.output(greenPin, RPi.GPIO.HIGH)
        print("Zapinam LEDky: svieti zelena\n")
    else: 
        if(pmTen <= 60 and pmTwoFive <= 25):
            RPi.GPIO.output(yellowPin, RPi.GPIO.HIGH)
            print("Zapinam LEDky: svieti zlta\n")
        else:
            RPi.GPIO.output(redPin, RPi.GPIO.HIGH)
            print("Zapinam LEDky: svieti cervena\n")
    if(alarm == True):
        RPi.GPIO.output(smokingPin, RPi.GPIO.HIGH)
        print("Zapinam LEDky: svieti alarmova cervena\n")

# vlozenie udajov do databazy
def sqlInsert(measurementTime, pmTwoFive, pmTen, alarm):
    
    cursor = databaseConnection.cursor() # vytvorenie kurzoroveho objektu na vlozenie dat do databazy
    sqlQuery = "INSERT INTO pmmeasurement (dateTime, pm25, pm10, alarm) VALUES (%s, %s, %s, %s)" # prikaz na vlozenie dat do databazy
    values = (measurementTime, pmTwoFive, pmTen, alarm) # hodnoty, ktore maju byt vlozen
    cursor.execute(sqlQuery, values)    # vykonanie prikazu s hodnotami
    databaseConnection.commit()         # potvrdenie prikazu
    valueMessage = str(getDate()) + ": Spojenie uspesne, udaje vlozene (" + measurementTime + ", " + str(pmTwoFive) + ", " + str(pmTen) + ", " + str(alarm) +")"
    logging.info(valueMessage)          # zalogovanie o spojeni

# nacitanie predoslych hodnot
if os.path.exists(prevInstanceFile): # ak existuje subor s predoslymi hodnotami...
    readFromFile(prevInstanceFile, "r")          # precitanie suboru
    if(str(readFile[0]).split("\n")[-2] == "True"): # split do prvku vlozi dve hodnoty, jedna je s textom a druha obsahujuc \n, [-2] toto \n odstrani
        asleep = True
    else:
        asleep = False
    if(str(readFile[1]).split("\n")[-2] == "True"): # nacitanie predoslej hodnoty alarmu, boolean sa zo stringu dostat neda, preto sa porovnavaju stringy na zaklade coho je vyhodnoteny ako true/false
        prevAlarm = True
        pmBeforeAlarm = float(readFile[2])          # nacitanie hodnoty PM2.5 pred alarmom
    else:
        prevAlarm = False
    alarmCount = int(readFile[3])                   # pocet alarmov za sebou
else:
    asleep = True                                   # pre pripad ze senzor bol uspaty a informacia o tomto uspati nacitana nebola je pre istotu potrebne predpokladat, ze naozaj uspaty bol

if os.path.exists(measurementsFile): # ak existuje subor so seriou poslednych hodnot...
    prevExists = True                               # informacia o tom, ze tieto hodnoty boli nacitane
    readFromFile(measurementsFile, "r")             # precitanie suboru
    prevTwoFive = float(readFile[0])                # nacitanie predoslej hodnoty PM2.5
    lines = getLines(measurementsFile)              # zistenie poctu riadkov
    for i in range(0, lines):
        prevMeasurements.append(float(readFile[i])) # vlozenie hodnot z precitaneho suboru do pola
    if(lines != 0):                                 # aby sa nahodou nedelilo nulou ###!!! dat na avgPrev = sum(prevMeasurements)/len(prevMeasurements), nebude musiet byt podmienka s lines ked sa to tyka pola
        avgPrev = sum(prevMeasurements) / lines     # vypocitanie priemeru hodnot
    print("Predosle hodnoty nacitane: " + str(prevMeasurements))
    print("Priemer poslednych (" + str(lines) + ") hodnot: " + str(round(sum(prevMeasurements), 2)) + " / " + str(lines) + " = " + str(round(avgPrev, 2)))
    print("Posledna hodnota PM2.5: " + str(prevTwoFive) + "\n")

    if(lines == 30):                                # ak je hodnot ulozenych 30...
        isFull = True                               # informacia o tom, ze hodnot je 30
        i = getLines(measurementsFile) - 1
        while(i > 0):
            prevMeasurements[i] = prevMeasurements[i - 1] # vlozenie hodnoty i-1 -tej adresy do i-tej, resp. posunutie hodnot o jednu adresu vyssie aby sa mohla na zaciatok ulozit nova
            i -= 1
        print("Predoslych hodnot je 30, boli preadresovane: " + str(prevMeasurements) + "\n")
    else:
        print("Pocet hodnot: " + str(len(prevMeasurements)) + ", nie je potrebne ich preadresovat.\n")
else:
    print("Subor s predoslymi hodnotami neexistuje, s premennymi sa nebude pracovat.\n")

# meranie
try:
    currTime = getDate()        # zisti cas
    if(isNight == False):       # ak nie je noc
        sensorRead()            # odmera hodnoty
    else:
        if(currTime.minute == 30 or currTime.minute == 59): # ak je noc ale je 30ta alebo 59ta minuta hodiny
           sensorRead()                                     # odmera ajtak
        else:                                               # ak nie...
            sensorSleep()                                   # uspi senzor
            print("Je noc, vypinam senzor")
            quit()                                          # vypnutie programu
except:
    writeToFile(prevInstanceFile, "w", [asleep, alarm, pmBeforeAlarm, alarmCount]) # zapis informacii potrebnych pre dalsie zapnutie
    if(isNight == False): # ak nastal problem s citanim hodnot zo senzora a nie je noc (preto, lebo quit() z bloku try prejde do bloku except a obsah bloku except by sa v noci vykonat nemal
        print("Senzor je nedostupny, program sa konci.")
        RPi.GPIO.output(redPin, RPi.GPIO.LOW)   # vypnutie LEDiek
        RPi.GPIO.output(yellowPin, RPi.GPIO.LOW)
        RPi.GPIO.output(greenPin, RPi.GPIO.LOW)
        RPi.GPIO.output(smokingPin, RPi.GPIO.LOW)
        valueMessage = str(getDate()) + ": Udaje nezaznamenane, senzor odpojeny"
        logging.error(valueMessage) # zalogovanie informacii o nedostupnosti senzora
    if(isNight == True):
        print("V noci meranie neprebieha, program sa konci")
        if(os.path.exists(measurementsFile)):
            os.remove(measurementsFile) # odstranenie suboru s viacerymi hodnotami, rano by udaje namerane pocas noci neboli aktualne

else:
    while(pmTwoFive > pmMaxTwoFive or pmTen > pmMaxTen or (pmTwoFive == 26.2 and pmTen < 0.2) or pmTwoFive == 0 or pmTen == 0): # ak su namerane hodnoty "nespravne"
        if(pmTwoFive == 26.2 and pmTen < 0.2):
            valueMessage = str(getDate()) + ": Nespravne udaje: " + measurementTime + " | PM2.5: " + str(pmTwoFive) + " | PM10: " + str(pmTen)
            logging.error(valueMessage) # zalogovanie informacii o tom, ci su to pozostatky zo zobudenia senzora
        else:
            valueMessage = str(getDate()) + ": Nadmerne velke udaje: " + measurementTime + " | PM2.5: " + str(pmTwoFive) + " | PM10: " + str(pmTen)
            logging.error(valueMessage) # alebo nelogicky vysoke hodnoty
        print("Namerane hodnoty su nespravne, cakam 5s pre dalsie...")
        wait(5)                         # pockanie 5s pre ine hodnoty
        serialConnection.flushInput()   # odstranenie potencialne zlych hodnot po prebudeni senzora
        sensorRead()                    # odmeranie hodnot

# vyhodnotenie
    if(prevExists == True and isNight == False): # ak existuju hodnoty, od ktorych sa da odvodit alarm a ak nie je noc...
        if((((avgPrev < 5 and pmTwoFive > avgPrev + 3) or pmTwoFive > avgPrev + alarmSens) and avgPrev != 0 and prevAlarm == False) or (pmTwoFive > prevTwoFive + alarmSens and prevAlarm == True)): # vypocitanie pravdivosti alarmu
            print("!!! Fajcenie !!!\nHodnoty: PM2.5: " + str(pmTwoFive) + "\nPredosla PM2.5: " + str(prevTwoFive) + ", priemer poslednych merani: " + str(round(avgPrev, 2)) + "\n")
            alarm = True
            pmBeforeAlarm = avgPrev         # ulozenie priemernej hodnoty PM2.5 pred alarmom
            if(prevAlarm == False):         # aby sa nepipalo viackrat za sebou
                alarmBuzzer()               # zapipanie
            alarmCount = 0                  # kedze bol alarm vyhodnoteny zas, malo by sa zacat zas od nuly
            valueMessage = str(getDate()) + ": ALARM, udaje: PM2.5: " + str(pmTwoFive) + ", PREV2.5: " + str(prevTwoFive) + ", AVG: " + str(avgPrev)
            logging.warning(valueMessage)   # zalogovanie alarmu
        else:
            if(prevAlarm == True and alarmCount < 10):    # ak nebol novy alarm, predosle alarm bol a nebolo ich 10 za sebou...
                if(pmTwoFive > pmBeforeAlarm * 1.2 or (pmBeforeAlarm < 1 and pmTwoFive > pmBeforeAlarm * 2)):    # ak hodnota neklesla na istu uroven
                    print("Hodnota PM2.5 neklesla na " + str(pmBeforeAlarm * 1.2) + ", alarm sa nevypina.\n")
                    alarm = True            # alarm ostava pravdivy
                    alarmCount += 1         # zvysenie poctu alarmov za sebou
            else:
                alarmCount = 0              # vypnutie alarmu ak ich bolo desat za sebou, pre pripad ze bol
                                            # vyhodnoteny zle a nemohol by sa inak vypnut
    ledOn()                                 # zapnutie LEDiek

    print("Zapisujem stavove hodnoty pre dalsiu instanciu programu.\n")
    writeToFile(prevInstanceFile, "w", [asleep, alarm, pmBeforeAlarm, alarmCount])   # zapisanie hodnot
    
    print("Aktualnu hodnotu zapisujem do serie predoslych hodnot.")
    if(isFull == True):                     # ak je hodnot ulozenych tridsat a su preadresovane,
        prevMeasurements[0] = pmTwoFive     # aktualna hodnota PM2.5 sa ulozi do nulteho prvku
    else:                                   # ak ich tridsat nie je
        prevMeasurements.append(pmTwoFive)  # aktualna hodnota PM2.5 sa ulozi na koniec pola
        temp = prevMeasurements[0]          # hodnota nulteho prvku sa ulozi do docasnej premennej
        prevMeasurements[0] = prevMeasurements[len(prevMeasurements) - 1 ] # aktualna hodnota sa vlozi do nulteho prvku
        prevMeasurements[len(prevMeasurements) - 1 ] = temp # predosla hodnota nulteho prvku sa ulozi do posledneho, kde bola aktualna

    print("Predosle hodnoty zapisujem do suboru.\n")
    writeToFile(measurementsFile, "w", prevMeasurements)

    # vlozenie udajov do databazy
    try:
        print("Spajam sa s Ms SQL databazou. . .")
        databaseConnection = pymssql.connect(server = msSqlServer, user = msSqlUser, password = msSqlPassword, database = msSqlDatabaseName) # spojenie sa s databazou

        # vyprazdenie buffera
        if os.path.exists(bufferFile): # ak su nejake udaje ulozene v bufferi..
            readFromFile(bufferFile, "r") # precitanie obsahu buffera
            lines = getLines(bufferFile) # zistenie poctu riadkov v bufferi
            i = 0
            while(i < lines): # nacitanie kazdeho potrebneho prvku
                bufferTwoFive = float(readFile[i])
                bufferTen = float(readFile[i + 1])
                bufferTime = str(readFile[i + 2]).split("\n")[-2]
                stringBufferAlarmState = str(readFile[i + 3]).split("\n")[-2]
                if(stringBufferAlarmState == "True"):
                    bufferAlarmState = True
                else:
                    bufferAlarmState = False
                i = i + 4 # posunutie indexu o 4 aby sa precitala dalsia sada dat
                sqlInsert(bufferTime, bufferTwoFive, bufferTen, bufferAlarmState) # vlozenie udajov do databazy

            os.remove(bufferFile) # vymazanie suboru po vlozeni udajov
            valueMessage = str(getDate()) + ": Udaje z buffera vlozene, buffer vyprazdneny"
            logging.warning(valueMessage) # zalogovanie o vyprazdneni
            print("Buffer bol vyprazdneny")

        sqlInsert(measurementTime, pmTwoFive, pmTen, alarm) # vlozenie aktualnych udajov do databazy
        print("Spojenie s Ms SQL databazou uspesne: Vlozene udaje: [" + str(pmTwoFive) + ", " + str(pmTen) + ", " + measurementTime + ", " + str(alarm) + "]")

        databaseConnection.close() # ukoncenie spojenia s databazou
    except:
        writeToFile(bufferFile, "a", [pmTwoFive, pmTen, measurementTime, alarm]) # ak spojenie zlyha, udaje su ulozene do buffera
        valueMessage = str(getDate()) + ": Spojenie s Ms SQL databazou neuspesne, udaje: PM2.5: " + str(pmTwoFive) + ", PM10: " + str(pmTen) + ", alarm: " + str(alarm)
        logging.error(valueMessage) # informacie o zlyhani su zalogovane
        print("Spojenie s Ms SQL databazou neuspesne, udaje ulozene do buffera. [" + str(pmTwoFive) + ", " + str(pmTen) + ", " + measurementTime + ", " + str(alarm) + "]")

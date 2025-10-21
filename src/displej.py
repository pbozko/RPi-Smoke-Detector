from PIL import Image
from PIL import ImageDraw
from PIL import ImageFont
import Adafruit_SSD1306
import time
import datetime
import os
import RPi.GPIO

RPi.GPIO.setwarnings(False)
RPi.GPIO.setmode(RPi.GPIO.BCM)
RPi.GPIO.setup(19, RPi.GPIO.IN, pull_up_down=RPi.GPIO.PUD_DOWN)

display = Adafruit_SSD1306.SSD1306_128_32(rst=None)
display.begin()
display.clear()
display.display()

measurementsFile = "/var/ram/measurements.txt"
screenStateFile = "/var/ram/screenState.txt"

width = display.width
height = display.height
image = Image.new('1', (width, height))
draw = ImageDraw.Draw(image)
top = -2

def screenClear():
    draw.rectangle([0,0,128,32], fill=0)
    display.image(image)
    display.display()
    wait(0.5)
    
def screenChange():
    display.image(image)
    display.display()

def readFromFile(path, mode):
    global readFile                     
    
    openedFile = open(path, mode)       
    readFile = openedFile.readlines()     
    openedFile.close()

def writeToFile(path, mode, data):
    openedFile = open(path, mode)
    for each in data:
        openedFile.write(str(each))

def wait(seconds):
    time.sleep(seconds) 

def getPm():
    global maxValue
    global minValue
    global avgValue
    global rangeValue
    global pm
    pm = []

    
    for i in range(0, len(readFile)):
        pm.append(float(readFile[i]))

    if(len(pm) > 5):
        maxValue = 0
        minValue = 1000
        for i in range(0, len(pm)):
            if(pm[i] < minValue):
                minValue = pm[i]
            if(pm[i] > maxValue):
                maxValue = pm[i]
        if(maxValue < 6):
            minValue = 0
        rangeValue = maxValue - minValue
        maxValue = round(maxValue)
        minValue = round(minValue)
        avgValue = round((sum(pm))/len(pm))
    else:
        end()

def buttonPressed():
    global screen
    counter = 0

    if(prevButtonState == 0):
        if(RPi.GPIO.input(19) == 1):
            i = 0
            while(i<2):
                counter = counter + RPi.GPIO.input(19)
                i = i + 1
            if(counter > 1):
                prevScreenState = screen
                screen = screen * (-1)

def showPm():
    readFromFile(measurementsFile, "r")
    font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDisplay-Regular.ttf", 17)
    draw.text((0, top),   "PM2.5:   " + str(readFile[0]),  font=font, fill=255)
    draw.text((0, top+15), "Time: " + str(startTime.strftime("%H:%M:%S")), font=font, fill=255)

def showGraph():
    font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDisplay-Regular.ttf", 8)
    draw.text((11,23), "1      5     10      15      20      25     30", font=font, fill=1)
    draw.text((0,-2), str(maxValue), font=font, fill=1)
    draw.text((0, 10), str(avgValue), font=font, fill=1)
    draw.text((0, 22), str(minValue), font=font, fill=1)
    draw.line([8,0,8,24],1,1)
    draw.line([8,24,128,24],1,1)
    i = 8
    while(i<128):
        draw.line([i,round((maxValue-avgValue)/rangeValue*24),i+4,round((maxValue-avgValue)/rangeValue*24)],1,1)
        draw.line([i,0,i+4,0],1,1)
        i = i + 8
    u = 27
    while(u<128):
        q = 24
        while(q>-1):
            draw.line([u,q,u,q-4],1,1)
            q=q-8
        u=u+20
    g=8
    i=0
    y=round((maxValue-pm[0])/rangeValue*24)
    while(g<128 and i<len(pm)):
        draw.line([g, y, g+4, round((maxValue-pm[i])/rangeValue*24)],1,1) 
        y=round((maxValue-pm[i])/rangeValue*24)
        g=g+4
        i=i+1

def end():
    screenClear()
    font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDisplay-Regular.ttf", 17)
    draw.text((0, top), "  NOT ENOUGH",  font=font, fill=255)
    draw.text((0, top+15), "          DATA",  font=font, fill=255)
    screenChange()
    quit()

font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDisplay-Regular.ttf", 17)
draw.text((0, 7), "  LOADING DATA",  font=font, fill=255)
screenChange()

startTime = datetime.datetime.now()
wait(5)

if(os.path.exists(measurementsFile)):
    readFromFile(measurementsFile, "r")
    getPm()
else:
    end()

if(os.path.exists(screenStateFile)):
    readFromFile(screenStateFile, "r")
    screen = int(readFile[0])
else:
    screen = 1

prevButtonState = 0
prevScreenState = 0

currTime = datetime.datetime.now()
while (currTime.minute == startTime.minute):

    buttonPressed()
    if(prevScreenState != screen):
        screenClear()
        if(screen == -1):
            showPm()
        if(screen == 1):
            showGraph()
        screenChange()

    prevScreenState = screen
    if(RPi.GPIO.input(19)==1):
        prevButtonState = 1
    else:
        prevButtonState = 0
    wait(0.2)
    currTime = datetime.datetime.now()
writeToFile(screenStateFile, "w", str(screen))
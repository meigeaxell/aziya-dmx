#include <iostream>

#include <LsHardDevKit.h>

//the size of buffer we use, we we get back some string from DHDK
#define STR_BUFFER_SIZE 64

using namespace std;

int main(int argc, char *argv[])
{
    bool result;
    cout << "    START Simple CPP DEMO      " << endl;

    DHDK_DEVICE_HANDLE hDevice = DHDK_INVALID_HANDLE;
    DHDK_DMX_UNIVERSE_HANDLE hUniverse = DHDK_INVALID_HANDLE;
    DHDK_UINT deviceCount = 0;
    DHDK_UINT universeCount = 0;
    DHDK_UINT universeFeature = 0;
    DHDK_UINT liveChannelCount = 0;
    DHDK_UINT serial = 0;
    DHDK_UINT protocol = 0;
    bool saSupported = false;


//------------ Initializing and enumerate Device
    cout << "initializing DHDK" << endl;

    const char SoftwareName[] = "CppDemo";
    DHDK_init(DHDK_DASUSB | DHDK_DASNET, SoftwareName);

    cout << "enumerating Devices...." << endl;
    result = DHDK_enumerate();

    if(!result)
    {
        cout << "Failled to enumerate  Devices, Error:" << DHDK_getLastError() << endl;
        goto safeExit;
    }

    deviceCount = DHDK_getDeviceCount();

    if(deviceCount == 0)
    {
        cout << "No Device Found, about to quit...."  << endl;
        goto safeExit;
    }
    else
    {
        cout << "We Found " << deviceCount << " Device(s)" << endl;
    }

//----------- get and open device

    cout << "Try To Open Device[0]" << endl;

    hDevice = DHDK_getDevice(0);

    cout << "Device Handle is:" << hDevice << endl;
    if(hDevice == DHDK_INVALID_HANDLE)
    {
        //Normally should never append, please report us if you failled here!
        cout << "Handle is invalide! Exiting..." << endl;
        goto safeExit;
    }

    cout << "opening Device...." << endl;
    result = DHDK_openDevice(hDevice);

    if(!result)
    {
        cout << "Failed to open device... Errror: " << DHDK_getLastError()  << endl;
        goto safeExit;
    }

    cout << "Device is Open" << endl;

//----------------- Display some information about the Device
    cout << "Device Protocole is    : ";
    protocol = DHDK_getDeviceProtocol(hDevice);
    switch(protocol)
    {
    case DHDK_DASNET:
        cout << "Network" << endl;
        break;
    case DHDK_DASUSB:
        cout << "USB" << endl;
        break;
    default:
        cout << "undefined" << endl;
        break;
    }

    char deviceTypeName[STR_BUFFER_SIZE];
    result = DHDK_getDeviceTypeName(hDevice, deviceTypeName, sizeof(deviceTypeName));
    if(result)
    {
        cout << "Device Type Name is    : " << deviceTypeName << endl;
    }
    else
    {
        cout << "Failled dto get Device Type Name, with error: " << DHDK_getLastError() << endl;
    }

    char deviceName[STR_BUFFER_SIZE];
    result = DHDK_getDeviceName(hDevice, deviceName,  sizeof(deviceName));
    if(result)
    {
        cout << "Device Name is         : " << deviceName << endl;
    }
    else
    {
        cout << "Failled to get Device Type Name, with error: " << DHDK_getLastError() << endl;
    }


    char productName[STR_BUFFER_SIZE];
    result = DHDK_getProductName(hDevice, productName,  sizeof(deviceName));
    if(result)
    {
        cout << "Product Name is       : " << productName << endl;
    }
    else
    {
        cout << "Failled to get Product Name, with error: " << DHDK_getLastError() << endl;
    }

    serial = DHDK_getDeviceSerial(hDevice);
    if(serial)
    {
        cout << "Device Serial Number is: " << serial << endl;
    }
    else
    {
        cout << "Failled to get Serial Number, with error: " << DHDK_getLastError() << endl;
    }

    saSupported = DHDK_isStandAloneSupported(hDevice);
    if(saSupported)
    {
        cout << "Stand alone Mode       : YES" << endl;

        DHDK_UINT saChannels = DHDK_getMaxStandAloneChannels(hDevice);
        cout << "Standalone Channel     : " << saChannels << endl;
    }
    else
    {
        cout << "Stand alone Mode       : NO" << endl;
    }





    universeCount = DHDK_getDmxUniverseCount (hDevice);
    if(universeCount)
    {
        cout << "Device Universe Count  : " << universeCount << endl;
    }
    else
    {
        cout << "the Device has no Dmx universe, about to exit" <<  endl;
        goto safeExit;
    }


//---------------- Sending DMX to first Universe

    cout << "Get Universe[0]" << endl;
    hUniverse =  DHDK_getDmxUniverse(hDevice, 0);
    cout << "Device Handle is:" << hUniverse << endl;
    if(hUniverse == DHDK_INVALID_HANDLE)
    {
        //Normally should never append, please report us if you failled here!
        cout << "Handle is invalide! Exiting..." << endl;
        goto safeExit;
    }

    liveChannelCount = DHDK_getLiveChannelsCount(hUniverse);
    cout << "Universe Channel Count : "<< liveChannelCount << endl;

    universeFeature =  DHDK_getDmxUniverseFeatures(hUniverse);
    if((universeFeature & DHDK_DMXOUT ) > 0)
    {
         cout << "Universe support Output: YES" << endl;
    }
    else
    {
         cout << "Universe support Output: NO" << endl;
    }

    if((universeFeature & DHDK_DMXIN ) > 0)
    {
         cout << "Universe support input : YES" << endl;
    }
    else
    {
         cout << "Universe support input : NO" << endl;
    }


    cout << "Configure universe to output" << endl;
    result = DHDK_configureDmxUniverse(hUniverse, DHDK_DMXOUT);
    if(!result)
    {
        cout << "Failled to configure universe as output Exiting..." << endl;
        goto safeExit;
    }


    //assume we have simple RGB device on adrress 0
//---Sending some DMX values

    unsigned char dmxbuffer[512];
    memset(dmxbuffer, 0, sizeof(dmxbuffer));

    cout << "Sending RED..." << endl;

    dmxbuffer[0] = 255;
    dmxbuffer[1] = 0;
    dmxbuffer[2] = 0;

    result = DHDK_sendDmx(hUniverse, dmxbuffer, sizeof(dmxbuffer));

    Sleep(2000);

    cout << "Sending GREEN..." << endl;

    dmxbuffer[0] = 0;
    dmxbuffer[1] = 255;
    dmxbuffer[2] = 0;

    result = DHDK_sendDmx(hUniverse, dmxbuffer, sizeof(dmxbuffer));

    Sleep(2000);

    cout << "Sending BLUE..." << endl;


    dmxbuffer[0] = 0;
    dmxbuffer[1] = 0;
    dmxbuffer[2] = 255;

    result = DHDK_sendDmx(hUniverse, dmxbuffer, sizeof(dmxbuffer));

    Sleep(2000);

//---------- close device and deinitialisation

safeExit:

    if(hDevice != DHDK_INVALID_HANDLE)
    {
        cout << "Closing Device..." << endl;
        DHDK_closeDevice(hDevice);
        cout << "Device is closed" << endl;
    }


    cout << "unloading DHDK..."  << endl;
    DHDK_deinit();
    cout << "DHDK is unloaded... " << endl;
    cout << "Good bye! " << endl;
}

/**
 * @file LsHardDevKit.h
 * @brief LsHardDevKit header file
 * @details CALLING CONVENTION:
 * - on WINDOWS STDCALL is used (like all Microsoft Win32 API)\n
 * - on other operating systems, the default CDECL calling convention is used
 *
 * THREADING\n
 * All functions are thread-safe except initialisation function DHDK_init and finalization function DHDK_deinit
 */

#ifndef __LS_HARDDEVKIT_HEADER__
#define __LS_HARDDEVKIT_HEADER__

#include "DHDK_ErrorCode.h"

#if defined _WIN32 || defined __CYGWIN__

#include <Windows.h>
#include <stdint.h>

#ifdef DHDK
//we are building in shared mode
#ifdef __GNUC__
#define DHDK_PUBLIC __attribute__ ((dllexport))
#else
#define DHDK_PUBLIC __declspec(dllexport) // Note: actually gcc seems to also supports this syntax.
#endif
#else
//we are loading the DLL
#ifdef __GNUC__
#define DHDK_PUBLIC __attribute__ ((dllimport))
#else
#define DHDK_PUBLIC __declspec(dllimport) // Note: actually gcc seems to also supports this syntax.
#endif
#endif

//#define DLL_PUBLIC
#define DLL_LOCAL
#else

#include <stdint.h>

#define WINAPI

#if __GNUC__ >= 4
#define DHDK_PUBLIC __attribute__ ((visibility ("default")))
#else
#define DHDK_PUBLIC
#endif

#endif

#define DHDK_API_VERSION 1


#ifdef __cplusplus
extern "C" {
#endif


typedef uintptr_t DHDK_UINT;//32 bits integer on 32 bits machine, 64bits integer on 64bits machine


#define DHDK_UINT_ERROR ((DHDK_UINT)((unsigned long)-1))
typedef DHDK_UINT DHDK_HANDLE;
#define DHDK_INVALID_HANDLE ((DHDK_HANDLE)((unsigned long)-1))
typedef DHDK_HANDLE DHDK_DEVICE_HANDLE;
typedef DHDK_HANDLE DHDK_DMX_UNIVERSE_HANDLE;
typedef DHDK_HANDLE DHDK_SHOW_HANDLE;
typedef DHDK_HANDLE DHDK_SCENE_HANDLE;
typedef DHDK_HANDLE DHDK_TIME_TRIGGER_HANDLE;
typedef DHDK_HANDLE DHDK_STEP_HANDLE;


/** 3 choices to process the enumration usb, net or both */
#define DHDK_DASUSB ((DHDK_UINT)1)
/** 3 choices to process the enumration usb, net or both */
#define DHDK_DASNET ((DHDK_UINT)2)
/** 3 choices to process the enumration usb, net or both */
#define DHDK_ALL    ((DHDK_UINT)((unsigned long)-1))


/**
 * @brief First function to call on start up
 * @param protocol the protocol you want to use `DHDK_DASUSB|DHDK_DASNET` for our USB devices and Ethernet devices
 * @param aSoftwareName a null terminated string that contains the name of your software
 * @warning this function is not treadsafe, and should not be called during any other function can be accessed
 */
DHDK_PUBLIC void WINAPI DHDK_init(DHDK_UINT protocol, const char *aSoftwareName);

/**
 * @brief To call when your application is leaving
 * @warning this function is not treadsafe, and should not be called during any other function can be accessed
 */
DHDK_PUBLIC void WINAPI DHDK_deinit();

/**
 * @brief Lists the devices available on your system
 * @return True if succeeded
 */
DHDK_PUBLIC bool WINAPI DHDK_enumerate();

/**
 * @brief Returns the number of devices enumerated on your system
 * @return the number of devices enumerated on your system
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getDeviceCount();

/**
 * @brief Returns the handle for the given device index
 * @param iDevice
 * @return handle for the given device index
 */
DHDK_PUBLIC DHDK_DEVICE_HANDLE WINAPI DHDK_getDevice(DHDK_UINT iDevice);

/**
 * @brief Opens the communication with the device
 * @param hDevice
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_openDevice(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Stops the communication with the device
 * @param hDevice
 */
DHDK_PUBLIC void WINAPI DHDK_closeDevice(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Returns the protocol of the device
 * @param hDevice handle of the device to query the protocol
 * @return the device's protocol
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getDeviceProtocol(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Gets the name of the type of the device (Hardware Name)
 * @param[in] fhDevice  handle of the device to query the name
 * @param[out] buffer   a pointer which will be filled with device name in utf8 codding
 * @param[in] size      size of buffer in char
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_getDeviceTypeName(DHDK_DEVICE_HANDLE fhDevice, char *buffer, DHDK_UINT size);

/**
 * @brief Gets the name of the device
 * @param[in] hDevice   handle of the device to query the name
 * @param[out] buffer   a pointer wher wil be filled device name in utf8
 * @param[in] size      size in char
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_getDeviceName(DHDK_DEVICE_HANDLE hDevice, char *buffer, DHDK_UINT size);

/**
 * @brief Gets the name of commercial product used
 * @param[in] fhDevice      handle of the device to query the name
 * @param[out] productName  a pointer which will be filled with device name in utf8 codding
 * @param[in] size          size of buffer in char
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_getProductName(DHDK_DEVICE_HANDLE fhDevice, char *productName, DHDK_UINT size);

/**
 * @brief Returns the device serial
 * @param hDevice
 * @return the device serial number
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getDeviceSerial(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Returns bitfield for active port
 * @details bit 0 is set if port 1 active, \n
 * bit 1,...
 * @param hDevice
 * @return the active ports bits field
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getPort(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Returns number of buttons on the device
 * @param hDevice
 * @return buttons number
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getButtonCount(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Returns the max count of port trigger that the device can handle
 * @param hDevice
 * @return max port trigger count
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getMaxPortTriggerCount(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Returns the state of button on the device
 * @param hDevice
 * @param iButton
 * @retval 0 means button released
 * @retval 1 means button pressed
 * @retval DHDK_UINT_ERROR mean an error occurred when reading port
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getButtonState(DHDK_DEVICE_HANDLE hDevice, DHDK_UINT iButton);

/**
 * Gets the button's name
 * @param[in] hDevice       handle of the device to get Button information
 * @param[in] iButton       the index of the Button
 * @param[out] buttonName   a pointer which will be filled with button name in utf8 encoding
 * @param[in] size          size of buffer in char
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_getButtonName(DHDK_DEVICE_HANDLE hDevice, DHDK_UINT iButton, char *buttonName, DHDK_UINT size);

/**
 * @brief Returns the device's DMX universes count. Enables to stop the communication with the device
 * @param hDdevice
 * @return The device's DMX universes count
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getDmxUniverseCount(DHDK_DEVICE_HANDLE hDdevice);

/**
 * @brief Returns the handle for the given universe number
 * @param hDevice
 * @param universeNumber
 * @return the handle for the given universe number
 */
DHDK_PUBLIC DHDK_DMX_UNIVERSE_HANDLE WINAPI DHDK_getDmxUniverse(DHDK_DEVICE_HANDLE hDevice, DHDK_UINT universeNumber);


#define DHDK_DMXOUT ((DHDK_UINT)1)
#define DHDK_DMXIN ((DHDK_UINT)2)
/**
* @brief Give support of Dmx universe as bitfield
* @param hDmxUniverse
* @code
if(getDmxUniverseFeatures(hDmxUniverse) & DHDK_DMXOUT)
{
//universe support DmxOut
}
 @endcode
 @return support of Dmx universe as bitfield
*/
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getDmxUniverseFeatures(DHDK_DMX_UNIVERSE_HANDLE hDmxUniverse);

/**
 * @brief Configures a DMX universe as output or input
 * @param hDmxUniverse a universe handle
 * @param mode value can be DHDK_DMXOUT, DHDK_DMXIN
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_configureDmxUniverse(DHDK_DMX_UNIVERSE_HANDLE hDmxUniverse, DHDK_UINT mode);

/**
 * @brief Returns the number of channels the given universe can output/input in live mode
 * @param hDmxUniverse a universe handle
 * @return the number of channels the given universe can output/input in live mode
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getLiveChannelsCount(DHDK_DMX_UNIVERSE_HANDLE hDmxUniverse);

/**
 * @brief Sends DMX signal
 * @param hDmxUniverse
 * @param dmxBuffer
 * @param size
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_sendDmx(DHDK_DMX_UNIVERSE_HANDLE hDmxUniverse, const unsigned char *dmxBuffer, DHDK_UINT size = 512);

/**
 * @brief Pool dmxReceive Buffer
 * @param hDmxUniverse
 * @param dmxBuffer pointer to a 512 bytes buffer
 * @param size
 * @return number of bytes copied into dmxBuffer
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_receiveDmx(DHDK_DMX_UNIVERSE_HANDLE hDmxUniverse, unsigned char *dmxBuffer, DHDK_UINT size = 512);


// NEW FUNCTION

/**
* @brief Tells whether the device supports standalone mode or not
* @param hDevice is the device
* @return true if standalone mode is supported; false otherwise
*/
DHDK_PUBLIC bool WINAPI DHDK_isStandAloneSupported(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Creates a show with a number of channels specify
 * @param nbChannels
 * @param hDevice
 * @return created show
 */
DHDK_PUBLIC DHDK_SHOW_HANDLE WINAPI DHDK_createCsaShow(DHDK_UINT nbChannels, DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Creates a scene for the current show and returns the handle of the scene.
 * @return created scene's handle
 */
DHDK_PUBLIC DHDK_SCENE_HANDLE WINAPI DHDK_createCsaScene(DHDK_SHOW_HANDLE hShow);

/**
 * @brief Creates a step for a specific scene
 * @param hShow
 * @param scene
 * @return DHDK_SCENE_HANDLE
 */
DHDK_PUBLIC DHDK_SCENE_HANDLE WINAPI DHDK_createCsaStep(DHDK_SHOW_HANDLE hShow, DHDK_SCENE_HANDLE scene);

/**
 * @brief Deletes a scene represented by its index.
 * @param hShow
 * @param aIndex
 * @return true if the scene was successfully deleted from the show; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_deleteCsaScene(DHDK_SHOW_HANDLE hShow, DHDK_UINT aIndex);

/**
 * @brief Deletes a step from the given scene
 * @param aIndex
 * @param hScene
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_deleteCsaStep(DHDK_UINT aIndex, DHDK_SCENE_HANDLE hScene);

/**
 * @deprecated
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getMaxChannels(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Returns the max channels for a device in stand alone mode. if a device can output stand alone on 2 FULL universes value will be 1024 (2x 512)
 * @param hDevice
 * @return the max channels for a device in stand alone mode
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getMaxStandAloneChannels(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Writes the demo show
 * @param hDevice
 * @return true if the show was successfully written; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_writeDemoShow(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Get steps count for the given scene
 * @param hScene
 * @return the steps count
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getCountStep(DHDK_SCENE_HANDLE hScene);

/**
 * @brief Get scences count
 * @param hShow
 * @return the scences count
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getSceneCount(DHDK_SHOW_HANDLE hShow);

/**
 * @brief Get the max scene index
 * @return the max scene index
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getMaxSceneIndex(DHDK_SHOW_HANDLE hShow);

/**
 * @brief Returns the scene at @p index from the show @p hShow
 * @param hShow
 * @param index
 * @return the scence handle for the given index
 */
DHDK_PUBLIC DHDK_SCENE_HANDLE WINAPI DHDK_getScene(DHDK_SHOW_HANDLE hShow, DHDK_UINT index);

/**
 * @brief Gets the english name of a scene
 * @param[in] hShow
 * @param[in] aIndex
 * @param[out] sceneName
 * @param[in] size
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_getEnglishNameForSceneCounter(DHDK_SHOW_HANDLE hShow, DHDK_UINT aIndex, char *sceneName, DHDK_UINT size);

/**
 * @brief Get a particular scene handle with a counter
 * @param hShow
 * @param counter
 * @return the scene for the given counter
 */
DHDK_PUBLIC DHDK_SCENE_HANDLE WINAPI DHDK_getSceneFromCounter(DHDK_SHOW_HANDLE hShow, DHDK_UINT counter);

/**
 * @brief Get a step from a scene
 * @param index
 * @param hScene
 * @return the step handle for the given index
 */
DHDK_PUBLIC DHDK_STEP_HANDLE WINAPI DHDK_getStep(DHDK_UINT index, DHDK_SCENE_HANDLE hScene);

/**
 * @brief Get the maximum number of scenes that the device can handle
 * @param hDevice
 * @return the maximum number of scenes that the device can handle
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getMaxSceneCount(DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Set channel for a step
 * @param aIndex
 * @param aValue
 * @param hStep
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_setValueChannel(DHDK_UINT aIndex, uint8_t aValue, DHDK_STEP_HANDLE hStep);

/**
 * @brief DHDK_setFadeTransitionChannel
 * @param hShow
 * @param aIndex
 * @param aFade
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_setFadeTransitionChannel(DHDK_SHOW_HANDLE hShow, DHDK_UINT aIndex, bool aFade);

/**
 * @brief Tells whether or not the show @p hShow has a fading transition for the channel @p aIndex
 * @param hShow
 * @param aIndex
 * @retval true if the show has a fading transition channel
 * @retval false if their is not fading transition
 */
DHDK_PUBLIC bool WINAPI DHDK_hasFadeTransitionChannel(DHDK_SHOW_HANDLE hShow, DHDK_UINT aIndex);


/**
 * @brief Get channel for a step
 * @param aIndex
 * @param hStep
 * @return channel's value
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getValueChannel(DHDK_UINT aIndex, DHDK_STEP_HANDLE hStep);

/**
 * @brief Get the number of channels computerized in a step
 * @param hStep
 * @return channels count
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_ChannelsCount(DHDK_STEP_HANDLE hStep);

/**
 * @brief Delete the current show
 * @param hShow
 * @return true if successfully deleted; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_deleteShow(DHDK_SHOW_HANDLE hShow);

/**
 * @brief Set fade time for a step
 * @param hStep
 * @param fadeTime fade time in milliseconds
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_setFadeTime(DHDK_STEP_HANDLE hStep, DHDK_UINT fadeTime);

/**
 * @brief Get fade time for a step
 * @param hStep
 * @return the fade time (milliseconds)
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getFadeTime(DHDK_STEP_HANDLE hStep);

/**
 * @brief Set hold time for a step
 * @param hStep
 * @param holdTime in milliseconds
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_setHoldTime(DHDK_STEP_HANDLE hStep, DHDK_UINT holdTime);

/**
 * @brief Get wait time for a step
 * @param hStep
 * @return wait time (milliseconds)
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getHoldTime(DHDK_STEP_HANDLE hStep);

/**
 * @brief Write a show
 * @param hShow
 * @param hDevice
 * @return true if the show was successfully written; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_writeShow(DHDK_SHOW_HANDLE hShow, DHDK_DEVICE_HANDLE hDevice);

/**
 * @brief Set the port trigger to the scene @p hScene
 * @param hScene
 * @param port can be 1,2,3,4,5...maxPort (example 8); 0 for disabled
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_addTriggerPortToScene(DHDK_SCENE_HANDLE hScene, DHDK_UINT port);

/**
 * @brief Set the port trigger address to the scene @p hScene. Address can be 1,2,3,4,5...maxAddress (example 255) 0 for disabled
 * @param hScene
 * @param address
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_setTriggerAddressToScene(DHDK_SCENE_HANDLE hScene, DHDK_UINT address);

/**
 * @brief Returns the address for the trigger.
 * @details if =1, port 1\n
 * if =2, port 2\n
 * if =3, port 1 AND port 2\n
 * if =4, port 3\n
 * if =12, port 3 AND port 4\n
 * etc... *\n
 * @param hScene
 * @return trigger's address
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getAddressTrigger(DHDK_SCENE_HANDLE hScene);


// ------- TIME TRIGGER MANAGEMENT  -----------

/**
 * @brief Add a time trigger
 * @param hShow
 * @param hScene
 * @param hTimeTrigger
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_addTimeTrigger(DHDK_SHOW_HANDLE hShow, DHDK_SCENE_HANDLE hScene, DHDK_TIME_TRIGGER_HANDLE hTimeTrigger);


/**
 * @brief Creates a time trigger for period day and period hour
 * @param fromMonth
 * @param fromDay
 * @param fromHour
 * @param fromMinute
 * @param toMonth
 * @param toDay
 * @param toHour
 * @param toMinute
 * @param repeatHour
 * @param repeatMinute
 * @return the created time trigger
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_createTimeTriggerPeriodDayPeriodHour(DHDK_UINT fromMonth, DHDK_UINT fromDay, DHDK_UINT fromHour, DHDK_UINT fromMinute, DHDK_UINT toMonth, DHDK_UINT toDay, DHDK_UINT toHour, DHDK_UINT toMinute, DHDK_UINT repeatHour, DHDK_UINT repeatMinute);


/**
 * @brief Creates a time trigger for a specific day and a period hour
 * @param month
 * @param day
 * @param fromHour
 * @param fromMinute
 * @param toHour
 * @param toMinute
 * @param eachHour
 * @param eachMinute
 * @return the created time trigger
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_createTimeTriggerSpecificDayPeriodHour(DHDK_UINT month, DHDK_UINT day, DHDK_UINT fromHour, DHDK_UINT fromMinute, DHDK_UINT toHour, DHDK_UINT toMinute, DHDK_UINT eachHour, DHDK_UINT eachMinute);


/**
 * @brief Creates a time trigger for a period day and specific hour
 * @param fromMonth
 * @param fromDay
 * @param toMonth
 * @param toDay
 * @param hour
 * @param minute
 * @return the created time trigger
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_createTimeTriggerPeriodDaySpecificHour(DHDK_UINT fromMonth, DHDK_UINT fromDay, DHDK_UINT toMonth, DHDK_UINT toDay, DHDK_UINT hour, DHDK_UINT minute);


/**
 * @brief Creates a time trigger for a specific day and a specific hour
 * @param month
 * @param day
 * @param hour
 * @param minute
 * @return the created time trigger
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_createTimeTriggerSpecificDaySpecificHour(DHDK_UINT month, DHDK_UINT day, DHDK_UINT hour, DHDK_UINT minute);


/**
 * @brief Creates a time trigger for every day and period hour
 * @param fromHour
 * @param fromMinute
 * @param toHour
 * @param toMinute
 * @param eachHour
 * @param eachMinute
 * @return the created time trigger
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_createTimeTriggerEveryDayPeriodHour(DHDK_UINT fromHour, DHDK_UINT fromMinute, DHDK_UINT toHour, DHDK_UINT toMinute, DHDK_UINT eachHour, DHDK_UINT eachMinute);


/**
 * @brief Creates a time trigger for every day and every hour
 * @param hour
 * @param minute
 * @return the created time trigger
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_createTimeTriggerEveryDayEveryHour(DHDK_UINT hour, DHDK_UINT minute);



/**
 * @brief Retrieve the description of time trigger
 * @param hTimeTrigger
 * @param timeTriggerString
 * @param size
 * @return true if succeeded; false otherwise
 */
DHDK_PUBLIC bool WINAPI DHDK_getTimeTriggerDescription(DHDK_TIME_TRIGGER_HANDLE hTimeTrigger, char *timeTriggerString, DHDK_UINT size);

/**
 * @brief Returns the handle of time trigger index for a specific scene
 * @param aIndex
 * @param hScene
 * @return the time trigger handle
 */
DHDK_PUBLIC DHDK_TIME_TRIGGER_HANDLE WINAPI DHDK_getTimeTrigger(DHDK_UINT aIndex, DHDK_SCENE_HANDLE hScene);

/**
 * @brief Returns the number of time triggers of a scene
 * @param hScene
 * @return number of time triggers
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getCountTimeTrigger(DHDK_SCENE_HANDLE hScene);


/**
 * @brief Returns the last error raised
 * @return the last error raised by calling thread
 */
DHDK_PUBLIC DHDK_UINT WINAPI DHDK_getLastError();

#ifdef  __cplusplus
}
#endif

#endif // __LS_HARDDEVKIT_HEADER__

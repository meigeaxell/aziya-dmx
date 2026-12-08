//------------------------------------------------------------------------
//
//                                  (c) 2010 Lightingsoft AG - Langendorf
//
//------------------------------------------------------------------------
///
/// \file DHDK_ErrorCode.h
/// \brief DHDK_ErrorCode's header file
///
//------------------------------------------------------------------------

#ifndef DHDK_ERRORCODE_H
#define DHDK_ERRORCODE_H

#include "DHDK_Deprecated.h"

/**
 * @brief All possible errors codes
 * @ingroup Error_Management
 * @warning when you add an error code here, please add also the description in XHL_Error::_description XHL_Error.cpp file, and follow changes to Simon
 */
typedef enum { // XHL_ErrorCode
    XHL_Error_NotSet = -1,

    XHL_Error_NoError = 0,                                      ///< `0`   When there is no error
    XHL_Success       = 0,                                      ///< `0`   No error, action succeeded. Because I prefer positive logic!

    XHL_Error_UnknownError,                                     ///< `1`   For unknown error

    XHL_Error_System_Network_LibraryNotInitialised,             ///< `2`   For Windows only, problem during WSA initialisation
    XHL_Error_XHL_InternalNetworkError,                         ///< `3`   Raised internally by XHL, when ethernet communication is working well, but unexpected result occurred
    XHL_Error_XHL_InvalidSocket,                                ///< `4`
    XHL_Error_System_Network_ConnectionRefused,                 ///< `5`
    XHL_Error_System_Network_TimeOut,                           ///< `6`
    XHL_Error_System_BrokenPipe,                                ///< `7`
    XHL_Error_System_InvalidSlot,                               ///< `8`
    XHL_Error_System_BadFile,                                   ///< `9`
    XHL_Error_System_PermissionDenied,                          ///< `10`  On UNIX, it's generally right management that does not allow program to use a USB device, on Windows it may raise this error instead of XHL_Error_XHL_DeviceAlreadyUsed, when device is busy by another app
    XHL_Error_System_OutOfMemory,                               ///< `11`
    XHL_Error_XHL_DeviceNotOpen,                                ///< `12`  Try to perform action on a closed device
    XHL_Error_System_Network_ConnectionDisconnectByPeer,        ///< `13`
    XHL_Error_XHL_DeviceDisconnected,                           ///< `14`
    XHL_Error_XHL_InvalidUsbTransfer,                           ///< `15`
    XHL_Error_XHL_DeviceAlreadyUsed,                            ///< `16`  Device is owned by another application, or is already busy
    XHL_Error_XHL_TimeOut,                                      ///< `17`  Timeout
    XHL_Error_XHL_InternalUsbError,                             ///< `18`  Raised internally to XHL, when USB request is properly performed, but unexpected result occurred
    XHL_Error_XHL_FunctionalityNotSupported,                    ///< `19`
    XHL_Error_XHL_ShowSizeIsTooBig,                             ///< `20`
    XHL_Error_XHL_ShowContainsTooMuchScenes,                    ///< `21`
    XHL_Error_XHL_ShowContainsTooMuchTimeTriggers,              ///< `22`
    XHL_Error_OutOfBounds,                                      ///< `23`
    XHL_Error_RTFM,                                             ///< `24`  Read That Fucking Manual, usually all stupid errors a programmer can do without checking he can do it
    XHL_Error_XHL_DongleLimitation,                             ///< `25`  Try to perform an operation not allowed due to dongle limitation
    XHL_Error_XHL_BadShowVersion,                               ///< `26`  Try to do operation on a version of show that is not supported
    XHL_Error_XHL_UnableToLoadShow,                             ///< `27`  Cannot load show, show might be corrupted
    XHL_Error_InvalidArgument,                                  ///< `28`  Arguments passed to XHL are not correct
    XHL_Error_TryAgain,                                         ///< `29`  User and or just upper layer to XHL must try again (or OS generated error not caugth by XHL), or system is currently busy, we must try again latter
    XHL_Error_InterruptedSystemCall,                            ///< `30`
    XHL_Error_OperationNotPermitted,                            ///< `31`
    XHL_Error_System_Network_AddressAlreadyInUse,               ///< `32`  Another program already use this network address (ip address + port) Many XHL based programs can be opened together, socket will be shared, but XHL with some other programs that don't share this socket can cause error.
    XHL_Error_FileNotFound,                                     ///< `33`  No such file or directory
    XHL_Error_XHL_CommunicationError,                           ///< `34`  Device does not reply as expected
    XHL_Error_XHL_DeviceAlreadyOpen,                            ///< `35`  The device is already opened by current XHL
    XHL_Error_XHL_FirmwareTooOld,                               ///< `36`  XHL is newer than firmware
    XHL_Error_XHL_VersionTooOld,                                ///< `37`  XHL is too old, firmware (or other) is newer than XHL and cannot provide backward compatibility
    XHL_Error_System_Network_is_unreachable,                    ///< `38`  (system error) no network adapter available (Windows XP error)
    XHL_Error_System_Network_Insufficient_buffer_space,         ///< `39`
    XHL_Error_System_InvalidHandle,                             ///< `40`  (system error) XHL try to use an invalid OS handle (generally should be caught by XHL)
    XHL_Error_System_Network_No_route_to_host,                  ///< `41`
    XHL_Error_System_BadCommand,                                ///< `42`
    XHL_Error_XHL_ShowCannotBeEmpty,                            ///< `43`  Show must contain at least one scene, or show memory is empty
    XHL_Error_XHL_InternalUsbErrorPipe,                         ///< `44`  USB request ignored by device, malformed request, device cannot handle this request...
    XHL_Error_System_GenFailure,                                ///< `45`  (system error) occurs sometime on Windows when unplugging a USB device
    XHL_Error_System_IO,                                        ///< `46`  (system error) occurs sometime on Windows when unplugging a USB device
    XHL_Error_System_InvalidAccessToMemoryLocation,             ///< `47`  (system error)
    XHL_Error_XHL_ShowFrequencyIsNotSupported,                  ///< `48`
    XHL_Error_XHL_ShowContainsTooMuchZones,                     ///< `49`
    XHL_Error_XHL_ShowContainsTooMuchPages,                     ///< `50`
    XHL_Error_XHL_CsaShowCannotContainEmptyScene,               ///< `51`
    XHL_Error_System_Network_ConnectionAbortedLocally,          ///< `52`
    XHL_Error_XHL_NapLimitation,                                ///< `53`
    XHL_Error_XHL_InternalError,                                ///< `54`  Something went wrong internally to the XHL
    XHL_Error_System_Network_SocketAlreadyClosed,               ///< `55`  (system error) Should be caught by XHL
    XHL_Error_XHL_MemoryIsEmpty,                                ///< `56`  No SD card
    XHL_Error_System_Operation_now_in_progress,                 ///< `57`  (system error) Should be caught by XHL
    XHL_Error_XHL_ShowTooMuchChannels,                          ///< `58`
    XHL_Error_System_Network_HostIsDown,                        ///< `59`
    XHL_Error_System_Class_Already_Exists,                      ///< `60`  (system error) Should be caught by XHL
    XHL_Error_XHL_UsbTransferCanceled,                          ///< `61`  (system error) Should be caught by XHL
    XHL_Error_AlmostOneBusFailedToEnumerate,                    ///< `62`  Generally error for multiple buses enumerations
    XHL_Error_XHL_OperationCannotBePerformedFromThisThread,     ///< `63`  Program (or XHL) tries to perform request from an invalid thread
    XHL_Error_XHL_TestFailed,                                   ///< `64`  Generic error when a test failed during production
    XHL_Error_XHL_WrongSerialNumber,                            ///< `65`  Device serial number is not in the expected range
    XHL_Error_XHL_TokenExpired,                                 ///< `66`  A production token is expired
    DHDK_Error_InvalidArguement,                                ///< `67`  For DevKit layer: invalid argument
    DHDK_Error_InvalidHandle,                                   ///< `68`  For DevKit layer: invalid handle
    DHDK_Error_NotInitialized,                                  ///< `69`  For DevKit layer: try to use devkit without having initialized it
    XHL_Error_HandleNoMoreValid,                                ///< `70`  Object associated to this handle has been destroyed
    XHL_Error_XHL_MissingFont,                                  ///< `71`  XHL cannot load font when writing a show (usually font.ttc file in working directory)
    XHL_Error_InvalidLocalPcClock,                              ///< `72`  The local PC clock is not valid
    XHL_Error_InvalidXhlLic,                                    ///< `73`  Invalid XhlLic
    XHL_Error_InvalidGFS,                                       ///< `74`  Invalid GFS, the required GFS does not exist into the device
    XHL_Error_EmptyTGFS,                                        ///< `75`  Invalid TGFS, or empty TGFS, user must be invited to connect its device to the store, or use software with internet connection
    XHL_Error_OutOfTimeGfs,                                     ///< `76`  Operation refused to be performed by device, because license expired, or trial period expired
    XHL_Error_XHL_RegaladeCommunicationError,                   ///< `77`  Regalade didn't replied as expected
    XHL_Error_InterfaceNotRegistered,                           ///< `78`  The interface is not registered, user must register the device to the store http://store.xxxxx.com
    XHL_Error_System_CannotResolveHostName,                     ///< `79`  Cannot resolve hostname
    XHL_Error_IAP_INVALID_COMMAND,                              ///< `80`  Invalid command.
    XHL_Error_IAP_SRC_ADDR_ERROR,                               ///< `81`  Source address is not on a word boundary.
    XHL_Error_IAP_DST_ADDR_ERROR,                               ///< `82`  Destination address is not on a correct boundary.
    XHL_Error_IAP_SRC_ADDR_NOT_MAPPED,                          ///< `83`  Source address is not mapped in the memory map. Count value is taken in to consideration where applicable.
    XHL_Error_IAP_DST_ADDR_NOT_MAPPED,                          ///< `84`  Destination address is not mapped in the memory map. Count value is taken in to consideration where applicable.
    XHL_Error_IAP_COUNT_ERROR,                                  ///< `85`  Bytes count is not multiple of 4 or is not a permitted value.
    XHL_Error_IAP_INVALID_SECTOR,                               ///< `86`  Sector number is invalid.
    XHL_Error_IAP_SECTOR_NOT_BLANK,                             ///< `87`  Sector is not blank.
    XHL_Error_IAP_SECTOR_NOT_PREPARED_FOR_WRITE_OPERATION,      ///< `88`  Command to prepare sector for writing operation was not executed.
    XHL_Error_IAP_COMPARE_ERROR,                                ///< `89`  Source and destination data are not the same.
    XHL_Error_IAP_BUSY,                                         ///< `90`  (11)flash programming hardware interface is busy
    XHL_Error_IAP_PARAM_ERROR,                                  ///< `91`  (12)Insufficient number of parameters or invalid parameter.
    XHL_Error_IAP_ADDR_ERROR,                                   ///< `92`  (13)Address is not on word boundary
    XHL_Error_IAP_ADDR_NOT_MAPPED,                              ///< `93`  (14)Address is not mapped in the memory map. Count value is taken in to consideration where applicable.
    XHL_Error_IAP_CMD_LOCKED,                                   ///< `94`  (15)Command is locked.
    XHL_Error_IAP_INVALID_CODE,                                 ///< `95`  (16)Unlock code is invalid.
    XHL_Error_IAP_INVALID_BAUD_RATE,                            ///< `96`  (17)Invalid baud rate setting.
    XHL_Error_IAP_INVALID_STOP_BIT,                             ///< `97`  (18)Invalid stop bit setting.
    XHL_Error_IAP_CODE_READ_PROTECTION_ENABLED,                 ///< `98`  (19)Code read protection enabled.
    XHL_Error_Regalade_UnregisteredCard,                        ///< `99`  Try to use unregistered card
    XHL_Error_InvalidLoginPassword,                             ///< `100` Invalid password or login
    XHL_Error_Regalade_InterfaceAlreadyRegistered,              ///< `101` User tried to register an already registered device
    XHL_Error_Regalade_InvalidSnKey,                            ///< `102` User gave an invalid SnKey
    XHL_Error_Regalade_SnKeyAlreadyRegistered,                  ///< `103` User gave an already registered Sn Key
    XHL_Error_Regalade_PermissionDenied,                        ///< `104` Regalade does not authorise to perform this action
    XHL_Error_DeviceInternalError,                              ///< `105` New error returned by device: in case of internal error inside the device
    XHL_Error_ISSP_Xres_Init_failed,                            ///< `106` ISSP init after Cypress reset failed
    XHL_Error_ISSP_Verify_SID_failed,                           ///< `107` ISSP SID not verified
    XHL_Error_ISSP_Erase_Target_failed,                         ///< `108` ISSP erase target failed
    XHL_Error_ISSP_Prog_Target_failed,                          ///< `109` ISSP prog target failed
    XHL_Error_ISSP_Read_Status_failed,                          ///< `110` ISSP read status failed
    XHL_Error_ISSP_Verif_Setup_failed,                          ///< `111` ISSP verif setup failed
    XHL_Error_ISSP_Read_ByteLoop_failed,                        ///< `112` ISSP read byteloop failed
    XHL_Error_ISSP_Secure_Target_failed,                        ///< `113` ISSP secure target failed
    XHL_Error_ISSP_Read_Security_failed,                        ///< `114` ISSP read security failed
    XHL_Error_ISSP_Target_Checksum_failed,                      ///< `115` ISSP target checksum failed
    XHL_Error_ISSP_Compare_Checksum_failed,                     ///< `116` ISSP compare checksum failed
    XHL_Error_ISSP_Incomplete_Transfer_Data,                    ///< `117` ISSP incomplete transfer data
    XHL_Error_ISSP_Capsens_Restart_failed,                      ///< `118` ISSP restart capsens failed
    XHL_Error_ISSP_Index_Not_Recognize,                         ///< `119` ISSP USB frame index not recognized
    XHL_Error_ISSP_Request_Not_Recognize,                       ///< `120` ISSP USB frame request not recognized
    XHL_Error_System_Network_ProtocolOptionNotAvailable,        ///< `121` Network protocol not available
    XHL_Error_XHL_CsaShowTimeTooLong,                           ///< `122` Wait time or fade time of a CsaScene is too long
    XHL_Error_FATFS_DISK_ERR,                                   ///< `123` A hard error occurred in the low level disk I/O layer
    XHL_Error_FATFS_INT_ERR,                                    ///< `124` Assertion failed
    XHL_Error_FATFS_NOT_READY,                                  ///< `125` The physical drive cannot work
    XHL_Error_FATFS_NO_FILE,                                    ///< `126` Could not find the file
    XHL_Error_FATFS_NO_PATH,                                    ///< `127` Could not find the path
    XHL_Error_FATFS_INVALID_NAME,                               ///< `128` The path name format is invalid
    XHL_Error_FATFS_DENIED,                                     ///< `129` Access denied due to prohibited access or directory full
    XHL_Error_FATFS_EXIST,                                      ///< `130` Access denied due to prohibited access
    XHL_Error_FATFS_INVALID_OBJECT,                             ///< `131` The file/directory object is invalid
    XHL_Error_FATFS_WRITE_PROTECTED,                            ///< `132` The physical drive is write protected
    XHL_Error_FATFS_INVALID_DRIVE,                              ///< `133` The logical drive number is invalid
    XHL_Error_FATFS_NOT_ENABLED,                                ///< `134` The volume has no work area
    XHL_Error_FATFS_NO_FILESYSTEM,                              ///< `135` There is no valid FAT volume
    XHL_Error_FATFS_MKFS_ABORTED,                               ///< `136` The f_mkfs() aborted due to any parameter error
    XHL_Error_FATFS_TIMEOUT,                                    ///< `137` Could not get a grant to access the volume within defined period
    XHL_Error_FATFS_LOCKED,                                     ///< `138` The operation is rejected according to the file sharing policy
    XHL_Error_FATFS_NOT_ENOUGH_CORE,                            ///< `139` LFN working buffer could not be allocated
    XHL_Error_FATFS_TOO_MANY_OPEN_FILES,                        ///< `140` Number of open files > _FS_LOCK
    XHL_Error_FATFS_INVALID_PARAMETER,                          ///< `141` Given parameter is invalid

    XHL_Error_NoSdCard,                                         ///< `142` There is no SD card inserted into the device
    XHL_Error_Dali_ANSWER_NOTHING_RECEIVED,                     ///< `143` The answer equals 0 (It's "NO" response)
    XHL_Error_Dali_ANSWER_TOO_EARLY,                            ///< `144` The answer frame is c too early
    XHL_Error_Dali_ANSWER_INVALID_DATA,                         ///< `145` The answer frame is coming with the bad data and logical timing exceed
    XHL_Error_Dali_DISCOVERY_FAILED,                            ///< `146` An error occurred during communication or firmware is wrong

    XHL_Error_XHL_WrongPassword,                                ///< `147` Wrong password
    XHL_Error_XHL_AccessPointNotFound,                          ///< `148` Cannot find target AP
    XHL_Error_NoSpaceLeftOnDevice,                              ///< `149` No space left on the device
    XHL_Error_Firm_Esp_FailedBaudRate,                          ///< `150` Failed to set baudrate to Esp device
    XHL_Error_Firm_Esp_FailedRestoreDefault,                    ///< `151` Failed to restart Esp device
    XHL_Error_RDM_NACKREPLY,                                    ///< `152` The RDM answer is NACK
    XHL_Error_EspXxxxDefective,                                 ///< `153` The EspXXXX is in defective state, or At is not supported on this platform

    XHL_Error_System_Network_InvalidAddress,                    ///< `154` Invalid network address

    //must be always the last
    XHL_Error_Count,//used for internal compilation


}XHL_ErrorCode;

#ifdef __cplusplus

const XHL_ErrorCode XHL_Error_IAP_BASE = static_cast<XHL_ErrorCode>(XHL_Error_IAP_INVALID_COMMAND - 1);
const XHL_ErrorCode XHL_Error_FATFS_BASE = static_cast<XHL_ErrorCode>(XHL_Error_FATFS_DISK_ERR - 1);
const XHL_ErrorCode XHL_Error_FATFS_END = XHL_Error_FATFS_INVALID_PARAMETER;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_FunctionalityNotSupportedByDevice,        "Use more general XHL_Error_XHL_FunctionalityNotSupported")                     = XHL_Error_XHL_FunctionalityNotSupported ;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_FirmwareTooRecent,                        "use more general XHL_Error_XHL_VersionTooOld")                                 = XHL_Error_XHL_VersionTooOld;

DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_InvalideUsbTransfert,                     "spelling mistake, use: XHL_Error_XHL_InvalidUsbTransfer")                      = XHL_Error_XHL_InvalidUsbTransfer;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_HandleNoMoreValide,                           "spelling mistake, use: XHL_Error_HandleNoMoreValid")                           = XHL_Error_HandleNoMoreValid;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_InvalideLocalPcClock,                         "spelling mistake, use: XHL_Error_InvalidLocalPcClock")                         = XHL_Error_InvalidLocalPcClock;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_InvalideXhlLic,                               "spelling mistake, use: XHL_Error_InvalidXhlLic")                               = XHL_Error_InvalidXhlLic;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_InvalideGFS,                                  "spelling mistake, use: XHL_Error_InvalidGFS")                                  = XHL_Error_InvalidGFS;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_InvalideLoginPasword,                         "spelling mistake, use: XHL_Error_InvalidLoginPassword")                        = XHL_Error_InvalidLoginPassword;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_Regalade_InvalideSnKey,                       "spelling mistake, use: XHL_Error_Regalade_InvalidSnKey")                       = XHL_Error_Regalade_InvalidSnKey;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_UnkownError,                                  "spelling mistake, use: XHL_Error_UnknownError")                                = XHL_Error_UnknownError;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_System_Network_LibraryNotInitilised,          "spelling mistake, use: XHL_Error_System_Network_LibraryNotInitialised")        = XHL_Error_System_Network_LibraryNotInitialised;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_ShowContainsTooMuchScene,                 "spelling mistake, use: XHL_Error_XHL_ShowContainsTooMuchScenes")               = XHL_Error_XHL_ShowContainsTooMuchScenes;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_ShowContainsTooMuchTimeTrigger,           "spelling mistake, use: XHL_Error_XHL_ShowContainsTooMuchTimeTriggers")         = XHL_Error_XHL_ShowContainsTooMuchTimeTriggers;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_ShowContaintsTwoMuchZone,                 "spelling mistake, use: XHL_Error_XHL_ShowContainsTooMuchZones")                = XHL_Error_XHL_ShowContainsTooMuchZones;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_ShowContaintsTwoMuchPages,                "spelling mistake, use: XHL_Error_XHL_ShowContainsTooMuchPages")                = XHL_Error_XHL_ShowContainsTooMuchPages;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_CsaShowCannoContaintsEmptyScene,          "spelling mistake, use: XHL_Error_XHL_CsaShowCannotContainEmptyScene")          = XHL_Error_XHL_CsaShowCannotContainEmptyScene;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_System_Network_ConnectionAbordedLocaly,       "spelling mistake, use: XHL_Error_System_Network_ConnectionAbortedLocally")     = XHL_Error_System_Network_ConnectionAbortedLocally;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_UsbtransfertCanceled,                     "spelling mistake, use: XHL_Error_XHL_UsbTransferCanceled")                     = XHL_Error_XHL_UsbTransferCanceled;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_AlmostOneBusFailledToEnumerate,               "spelling mistake, use: XHL_Error_AlmostOneBusFailedToEnumerate")               = XHL_Error_AlmostOneBusFailedToEnumerate;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_OperationCannontBePerformedFromThisThread,"spelling mistake, use: XHL_Error_XHL_OperationCannotBePerformedFromThisThread")= XHL_Error_XHL_OperationCannotBePerformedFromThisThread;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_InvalidLoginPasword,                          "spelling mistake, use: XHL_Error_InvalidLoginPassword")                        = XHL_Error_InvalidLoginPassword;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_Regalade_InterfaceAlreadyregistered,          "spelling mistake, use: XHL_Error_Regalade_InterfaceAlreadyRegistered")         = XHL_Error_Regalade_InterfaceAlreadyRegistered;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_System_Network_ProtocoleOptionNotAvailable,   "spelling mistake, use: XHL_Error_System_Network_ProtocolOptionNotAvailable")   = XHL_Error_System_Network_ProtocolOptionNotAvailable;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_AccesPointNotFound,                       "spelling mistake, use: XHL_Error_XHL_AccessPointNotFound")                     = XHL_Error_XHL_AccessPointNotFound;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_Firm_Esp_FailedRestorDefault,                 "spelling mistake, use: XHL_Error_Firm_Esp_FailedRestoreDefault")               = XHL_Error_Firm_Esp_FailedRestoreDefault;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_TestFailled,                              "spelling mistake, use: XHL_Error_XHL_TestFailed")                              = XHL_Error_XHL_TestFailed;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_System_Network_ConnexionRefused,              "spelling mistake, use: XHL_Error_System_Network_ConnectionRefused")            = XHL_Error_System_Network_ConnectionRefused;
DEPRECATED_API_MSG( const XHL_ErrorCode XHL_Error_XHL_InvalidUsbTransfert,                      "spelling mistake, use: XHL_Error_XHL_InvalidUsbTransfer")                      = XHL_Error_XHL_InvalidUsbTransfer;

#else
//Used when compiled by firmware
#define XHL_Error_IAP_BASE (XHL_Error_IAP_INVALID_COMMAND - 1)
#define XHL_Error_FATFS_BASE (XHL_Error_FATFS_DISK_ERR - 1)
#endif

#endif // DHDK_ERRORCODE_H

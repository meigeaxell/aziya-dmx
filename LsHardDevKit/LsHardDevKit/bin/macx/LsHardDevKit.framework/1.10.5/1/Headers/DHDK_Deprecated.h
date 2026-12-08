#ifndef DHDK_DEPRECATED_H
#define DHDK_DEPRECATED_H

//DEPRECATED API: ie there is a warning only when function is called from outside



#if defined(__clang__)

#define DEPRECATED(func) func __attribute__ ((deprecated))
#define DEPRECATED_MSG(func,msg) func __attribute__ ((deprecated(msg)))

#elif defined(__GNUC__)

#define DEPRECATED(func) func __attribute__ ((deprecated))
#if (__GNUC__ >= 5) || (__GNUC__ == 4 && __GNUC_MINOR__ >= 5) //GNU compiler support since version 4.5
#define DEPRECATED_MSG(func,msg) func __attribute__ ((deprecated(msg)))
#else
#define DEPRECATED_MSG(func,msg) func __attribute__ ((deprecated))
#endif

#elif defined(__KEIL__)

#define DEPRECATED(func) func __attribute__ ((deprecated))
#define DEPRECATED_MSG(func,msg) func __attribute__ ((deprecated(msg)))

#elif defined(_MSC_VER)

#define DEPRECATED(func) __declspec(deprecated) func
#define DEPRECATED_MSG(func,msg) __declspec(deprecated(msg)) func

#else

#pragma message("WARNING: You need to implement DEPRECATED for this compiler")
#define DEPRECATED(func) func
#define DEPRECATED_MSG(func,msg) func

#endif


#ifndef XHL_LIB


#define DEPRECATED_API(func) DEPRECATED(func)
#define DEPRECATED_API_MSG(func,msg) DEPRECATED_MSG(func,msg)

#else

#define DEPRECATED_API(func) func
#define DEPRECATED_API_MSG(func,msg) func

#endif



#endif // DHDK_DEPRECATED_H

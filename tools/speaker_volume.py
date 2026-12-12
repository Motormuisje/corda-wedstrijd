"""Read and set the Windows volume of the default speakers (no extra packages).

hold(percent) sets the volume for the duration of a recording and always puts
the previous volume and mute state back afterwards.
"""
import ctypes
from contextlib import contextmanager

_ole32 = ctypes.windll.ole32
_HRESULT = ctypes.c_long


class _GUID(ctypes.Structure):
    _fields_ = [('a', ctypes.c_ulong), ('b', ctypes.c_ushort), ('c', ctypes.c_ushort), ('d', ctypes.c_ubyte * 8)]


def _guid(text):
    value = _GUID()
    if _ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(value)) != 0:
        raise OSError('bad GUID ' + text)
    return value


def _call(pointer, index, *args, argtypes=()):
    """Call method number `index` of a COM object."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    function = ctypes.WINFUNCTYPE(_HRESULT, ctypes.c_void_p, *argtypes)(table[index])
    result = function(pointer, *args)
    if result < 0:
        raise OSError(f'audio call {index} failed: 0x{result & 0xFFFFFFFF:08X}')


def _endpoint():
    _ole32.CoInitializeEx(None, 0)
    _ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_ulong,
                                        ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    _ole32.CoCreateInstance.restype = _HRESULT
    enumerator, device, volume = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    result = _ole32.CoCreateInstance(ctypes.byref(_guid('{BCDE0395-E52F-467C-8E3D-C4579291692E}')), None, 23,
                                     ctypes.byref(_guid('{A95664D2-9614-4F35-A746-DE8DB63617E6}')),
                                     ctypes.byref(enumerator))
    if result < 0:
        raise OSError('no audio device enumerator')
    # IMMDeviceEnumerator::GetDefaultAudioEndpoint(render, multimedia)
    _call(enumerator, 4, 0, 1, ctypes.byref(device),
          argtypes=(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)))
    # IMMDevice::Activate(IAudioEndpointVolume)
    _call(device, 3, ctypes.byref(_guid('{5CDF2C82-841E-4546-9722-0CF74078229A}')), 23, None, ctypes.byref(volume),
          argtypes=(ctypes.POINTER(_GUID), ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
    return volume


def get():
    """(volume in percent, muted)"""
    volume, level, muted = _endpoint(), ctypes.c_float(), ctypes.c_int()
    _call(volume, 9, ctypes.byref(level), argtypes=(ctypes.POINTER(ctypes.c_float),))
    _call(volume, 15, ctypes.byref(muted), argtypes=(ctypes.POINTER(ctypes.c_int),))
    return round(level.value * 100, 1), bool(muted.value)


def set_level(percent, muted=False):
    volume = _endpoint()
    _call(volume, 7, ctypes.c_float(min(max(percent, 0), 100) / 100), None, argtypes=(ctypes.c_float, ctypes.c_void_p))
    _call(volume, 14, int(bool(muted)), None, argtypes=(ctypes.c_int, ctypes.c_void_p))


@contextmanager
def hold(percent):
    """Set the speaker volume for one recording; restore the previous state afterwards."""
    before, was_muted = get()
    if percent is not None:
        set_level(percent, False)
    try:
        yield {'before_percent': before, 'was_muted': was_muted,
               'during_percent': before if percent is None else float(percent)}
    finally:
        if percent is not None:
            set_level(before, was_muted)


if __name__ == '__main__':
    print('speaker volume: %s %%%s' % (get()[0], ' (muted)' if get()[1] else ''))

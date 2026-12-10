$ErrorActionPreference = 'Stop'

$source = @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

namespace SmartNutri.CameraEnumeration
{
    [ComImport, Guid("62BE5D10-60EB-11D0-BD3B-00A0C911CE86")]
    public class SystemDeviceEnumerator { }

    [ComImport, Guid("29840822-5B84-11D0-BD3B-00A0C911CE86"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ICreateDevEnum
    {
        [PreserveSig]
        int CreateClassEnumerator(ref Guid category, out IEnumMoniker enumerator, int flags);
    }

    [ComImport, Guid("55272A00-42CB-11CE-8135-00AA004BB851"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IPropertyBag
    {
        [PreserveSig]
        int Read([MarshalAs(UnmanagedType.LPWStr)] string name,
                 [MarshalAs(UnmanagedType.Struct)] out object value,
                 IntPtr errorLog);
        [PreserveSig]
        int Write([MarshalAs(UnmanagedType.LPWStr)] string name,
                  [MarshalAs(UnmanagedType.Struct)] ref object value);
    }

    public sealed class CameraDevice
    {
        public int DirectShowOrdinal { get; set; }
        public string FriendlyName { get; set; }
        public string DevicePath { get; set; }
    }

    public static class DirectShowCameraList
    {
        public static CameraDevice[] Enumerate()
        {
            var devices = new List<CameraDevice>();
            var systemDevices = (ICreateDevEnum)new SystemDeviceEnumerator();
            var category = new Guid("860BB310-5D01-11D0-BD3B-00A0C911CE86");
            IEnumMoniker monikers;
            int result = systemDevices.CreateClassEnumerator(ref category, out monikers, 0);
            if (result == 1) return devices.ToArray();
            if (result < 0) Marshal.ThrowExceptionForHR(result);

            try
            {
                var item = new IMoniker[1];
                while (monikers.Next(1, item, IntPtr.Zero) == 0)
                {
                    var moniker = item[0];
                    try
                    {
                        string path;
                        moniker.GetDisplayName(null, null, out path);
                        string name = "<friendly name unavailable>";
                        object bagObject = null;
                        try
                        {
                            var bagId = new Guid("55272A00-42CB-11CE-8135-00AA004BB851");
                            moniker.BindToStorage(null, null, ref bagId, out bagObject);
                            var bag = (IPropertyBag)bagObject;
                            object value;
                            if (bag.Read("FriendlyName", out value, IntPtr.Zero) >= 0 && value != null)
                                name = Convert.ToString(value);
                        }
                        catch { }
                        finally
                        {
                            if (bagObject != null && Marshal.IsComObject(bagObject))
                                Marshal.ReleaseComObject(bagObject);
                        }
                        devices.Add(new CameraDevice {
                            DirectShowOrdinal = devices.Count,
                            FriendlyName = name,
                            DevicePath = path
                        });
                    }
                    finally
                    {
                        Marshal.ReleaseComObject(moniker);
                    }
                }
            }
            finally
            {
                Marshal.ReleaseComObject(monikers);
                Marshal.ReleaseComObject(systemDevices);
            }
            return devices.ToArray();
        }
    }
}
'@

Add-Type -TypeDefinition $source -Language CSharp
$devices = [SmartNutri.CameraEnumeration.DirectShowCameraList]::Enumerate()
if (-not $devices -or $devices.Count -eq 0) {
    Write-Output 'No DirectShow video capture devices were enumerated.'
    exit 0
}
$devices | Select-Object DirectShowOrdinal, FriendlyName, DevicePath | ConvertTo-Json -Depth 3

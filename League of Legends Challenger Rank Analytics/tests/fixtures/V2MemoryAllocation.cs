using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public sealed class V2SyntheticAllocation : IDisposable
{
    [StructLayout(LayoutKind.Sequential)] struct MemoryCounters
    {
        public uint cb, PageFaultCount;
        public UIntPtr PeakWorkingSetSize, WorkingSetSize, QuotaPeakPagedPoolUsage, QuotaPagedPoolUsage;
        public UIntPtr QuotaPeakNonPagedPoolUsage, QuotaNonPagedPoolUsage, PagefileUsage, PeakPagefileUsage, PrivateUsage;
    }
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool K32GetProcessMemoryInfo(IntPtr process, out MemoryCounters counters, uint size);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern IntPtr VirtualAlloc(IntPtr address, UIntPtr size, uint allocationType, uint protect);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool VirtualFree(IntPtr address, UIntPtr size, uint freeType);
    readonly List<IntPtr> blocks = new List<IntPtr>();
    public long AllocatedBytes { get; private set; }
    public int LastNativeError { get; private set; }
    public ulong PrivateCommitBeforeLastAttempt { get; private set; }
    public ulong PrivateCommitAfterLastAttempt { get; private set; }
    public long LastRequestedBytes { get; private set; }
    static ulong ReadPrivateCommit()
    {
        MemoryCounters counters;
        if (!K32GetProcessMemoryInfo(GetCurrentProcess(),out counters,(uint)Marshal.SizeOf<MemoryCounters>()))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        return counters.PrivateUsage.ToUInt64();
    }
    public bool Allocate(long bytes)
    {
        if (bytes <= 0 || bytes > 1073741824L) throw new ArgumentOutOfRangeException("bytes");
        LastRequestedBytes=bytes;
        PrivateCommitBeforeLastAttempt=ReadPrivateCommit();
        IntPtr block = VirtualAlloc(IntPtr.Zero, new UIntPtr((ulong)bytes), 0x3000, 0x04);
        int error=block==IntPtr.Zero ? Marshal.GetLastWin32Error() : 0;
        PrivateCommitAfterLastAttempt=ReadPrivateCommit();
        if (block == IntPtr.Zero) { LastNativeError = error; return false; }
        blocks.Add(block); AllocatedBytes += bytes;
        // Touch one byte on each page so the fixture exercises working set too.
        for (long offset = 0; offset < bytes; offset += 4096)
            Marshal.WriteByte(new IntPtr(block.ToInt64() + offset), 1);
        return true;
    }
    public void Dispose()
    {
        foreach (IntPtr block in blocks) VirtualFree(block, UIntPtr.Zero, 0x8000);
        blocks.Clear();
    }
}

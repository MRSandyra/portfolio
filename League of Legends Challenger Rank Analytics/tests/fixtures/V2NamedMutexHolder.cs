using System;
using System.Threading;

// Controller-side concurrency fixture; never loaded by memory-stress workers.
public sealed class V2NamedMutexHolder : IDisposable
{
    readonly ManualResetEvent ready=new ManualResetEvent(false), release=new ManualResetEvent(false);
    readonly Thread thread;
    Exception failure;
    public V2NamedMutexHolder(string name)
    {
        thread=new Thread(() => {
            try {
                using (Mutex mutex=new Mutex(false,name)) {
                    mutex.WaitOne();ready.Set();
                    try { release.WaitOne(); } finally { mutex.ReleaseMutex(); }
                }
            } catch (Exception error) { failure=error;ready.Set(); }
        });
        thread.IsBackground=true;thread.Start();
        if (!ready.WaitOne(5000)) { release.Set();throw new TimeoutException("Mutex test holder did not start"); }
        if (failure!=null) throw new InvalidOperationException("Mutex test holder failed",failure);
    }
    public void Dispose() { release.Set();thread.Join(3000);ready.Dispose();release.Dispose(); }
}

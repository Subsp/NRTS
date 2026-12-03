"""Best-effort, text-only stacks for a timed-out Windows .NET Framework probe.

Nothing is built or attached at import time.  capture() is only for the timeout
path: its caller must terminate the stalled target afterwards, including when
the collector times out while the target is suspended.  No dump is produced.
"""
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


CLRMD_VERSION = "3.1.512801"
PROJECT = '''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <PlatformTarget>x64</PlatformTarget>
    <RuntimeIdentifier>win-x64</RuntimeIdentifier>
    <SelfContained>false</SelfContained>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
    <RestoreSources>https://api.nuget.org/v3/index.json</RestoreSources>
    <UseSharedCompilation>false</UseSharedCompilation>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Microsoft.Diagnostics.Runtime" Version="3.1.512801" />
  </ItemGroup>
</Project>
'''

# Official 3.1 source: microsoft/clrmd c9edb15ebd4c58a1f2db3e17693124b70235faa1,
# DataTarget.cs:356; ClrInfo.cs:97; ClrThread.cs:222; ClrRuntime.cs:399.
# Take() also bounds enumeration in versions whose maxFrames argument is unused.
PROGRAM = r'''using Microsoft.Diagnostics.Runtime;
using System.Text;

Console.OutputEncoding = new UTF8Encoding(false);
try
{
    if (args.Length != 1 || !int.TryParse(args[0], out int targetPid) || targetPid <= 0)
        throw new ArgumentException("Expected a positive target process ID.");
    Console.WriteLine($"UTC={DateTime.UtcNow:O} PID={targetPid} Collector64={Environment.Is64BitProcess}");
    Console.Out.Flush();
    using DataTarget target = DataTarget.AttachToProcess(targetPid, suspend: true);
    int runtimes = 0;
    foreach (ClrInfo info in target.ClrVersions)
    {
        string module = info.ModuleInfo.FileName;
        if (!string.Equals(Path.GetFileName(module), "clr.dll", StringComparison.OrdinalIgnoreCase))
            continue;
        ++runtimes;
        // Use the installed DAC adjacent to this target's actual Framework CLR.
        // Keep version-mismatch checks enabled; no symbol server or dump needed.
        string dac = Path.Combine(Path.GetDirectoryName(module)!, "mscordacwks.dll");
        Console.WriteLine($"CLR={info.Version} module={module} DAC={dac}");
        Console.Out.Flush();
        using ClrRuntime runtime = info.CreateRuntime(dac);
        foreach (ClrThread thread in runtime.Threads)
        {
            Console.WriteLine($"\nTHREAD managed={thread.ManagedThreadId} os={thread.OSThreadId} state={thread.State} alive={thread.IsAlive}");
            Console.Out.Flush();
            try
            {
                foreach (ClrStackFrame frame in thread.EnumerateStackTrace().Take(256))
                {
                    Console.WriteLine($"  SP={frame.StackPointer:x16} IP={frame.InstructionPointer:x16} {frame}");
                    Console.Out.Flush();
                }
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"STACK-ERROR os={thread.OSThreadId}: {ex}");
            }
        }
    }
    if (runtimes == 0)
        throw new InvalidOperationException("No .NET Framework clr.dll was found in the target.");
    Console.WriteLine("CAPTURE-COMPLETE");
    return 0;
}
catch (Exception ex)
{
    Console.Error.WriteLine(ex);
    return 2;
}
'''


def capture(pid, output_dir):
    """Write diagnostics to output_dir and return a status dict, without raising.

    Requires Windows, an x64 .NET 8 SDK/runtime, and NuGet access only when this
    optional timeout helper is called.  Build: 60 seconds; attach: 20 seconds.
    It prints managed frames, not a complete native stack or process memory.
    """
    output = Path(output_dir).resolve()
    result = {"status": "error", "pid": pid, "clrmd": CLRMD_VERSION}
    try:
        output.mkdir(parents=True, exist_ok=True)
        for phase in ("build", "stacks"):
            for stream in ("stdout", "stderr"):
                (output / ("clrmd-" + phase + "." + stream + ".txt")).write_text("", encoding="utf-8")
        status_file = output / "clrmd-status.txt"
        status_file.write_text("UTC=" + datetime.now(timezone.utc).isoformat() + "\n", encoding="utf-8")

        def note(message):
            with status_file.open("a", encoding="utf-8") as log:
                log.write(str(message) + "\n")

        def run(command, cwd, phase, timeout, environment):
            start = time.monotonic()
            with (output / ("clrmd-" + phase + ".stdout.txt")).open("wb") as stdout, \
                    (output / ("clrmd-" + phase + ".stderr.txt")).open("wb") as stderr:
                process = subprocess.Popen(command, cwd=cwd, env=environment, stdout=stdout, stderr=stderr,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                try:
                    code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    note(phase + " timed out after " + str(timeout) + " seconds")
                    # End the build's worker processes too.  Only the collector
                    # tree is killed here, never the target supplied by caller.
                    try:
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                       stdout=stderr, stderr=stderr, timeout=5, check=False,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    except Exception as ex:
                        note("collector cleanup: " + repr(ex))
                    if process.poll() is None:
                        process.kill()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        note("collector did not exit after termination request")
                    if phase == "stacks":
                        note("Target may still be suspended; caller must terminate the stalled probe.")
                    raise TimeoutError(phase + " timed out")
            note(phase + " exit=" + str(code) + " elapsed=" + format(time.monotonic() - start, ".3f") + "s")
            if code:
                raise RuntimeError(phase + " exited with code " + str(code))

        pid = int(pid)
        if os.name != "nt":
            raise RuntimeError("ClrMD live Framework capture requires Windows; no attach attempted.")
        if pid <= 0 or pid == os.getpid():
            raise ValueError("Expected the stalled probe's positive process ID, not this Python process.")
        dotnet = shutil.which("dotnet")
        if dotnet is None:
            raise FileNotFoundError("dotnet SDK was not found on PATH.")
        note("PID=" + str(pid) + " ClrMD=" + CLRMD_VERSION + " dotnet=" + dotnet)
        environment = os.environ.copy()
        environment.update(DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1", DOTNET_NOLOGO="1")
        with tempfile.TemporaryDirectory(prefix="nrts-clrstack-") as temporary:
            work = Path(temporary)
            project = work / "ClrStacks.csproj"
            project.write_text(PROJECT, encoding="utf-8")
            (work / "Program.cs").write_text(PROGRAM, encoding="utf-8")
            binary = work / "bin-out"
            run([dotnet, "build", str(project), "-c", "Release", "-o", str(binary),
                 "--nologo", "--disable-build-servers", "-v", "minimal"], work, "build", 60, environment)
            run([str(binary / "ClrStacks.exe"), str(pid)], work, "stacks", 20, environment)
        result["status"] = "captured"
        note("Text-only capture completed; no dump was created.")
    except Exception as ex:
        result["error"] = repr(ex)
        try:
            with (output / "clrmd-status.txt").open("a", encoding="utf-8") as log:
                log.write("ERROR " + repr(ex) + "\n")
        except OSError:
            # A diagnostic must not prevent private_run from killing its target.
            pass
    return result

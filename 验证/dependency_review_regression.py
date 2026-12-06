import argparse
import json
from pathlib import Path
import subprocess

from knowledge_core_regression import fixture, official, read
from trusted_review_regression import compile_runner


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Replay the signed review protocol into dependency maintenance.")
    parser.add_argument("--work",type=Path,required=True)
    work=parser.parse_args().work.resolve();work.mkdir(parents=True,exist_ok=False)
    project,source,_=fixture(work)
    source.write_text("The fixture record confirms that A and B designate the same modelled entity.\n"
                      "The fixture record explicitly uses A and B for two different modelled entities.\n",encoding="utf-8")
    (project/"report.log").write_text("Comparative context.\nOutside this assignment.\n",encoding="utf-8")
    original=official(project)
    binary=compile_runner(work);output=work/"results.json"
    result=subprocess.run([binary,project,output,"dependency-inputs"],capture_output=True,timeout=170)
    assert result.returncode==0,result.stderr.decode("utf-8","replace")
    assert official(project)==original
    print(json.dumps(read(output)))

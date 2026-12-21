"""Check all views with the unchanged package, including the bound W09 case."""
from pathlib import Path
import sys
from OutfitTransfer.check import check

if __name__=='__main__':
    folder,cache=map(Path,sys.argv[1:])
    check(folder,folder.name,[],external=cache)

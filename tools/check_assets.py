from prepare import FILES, ROOT, digest
bad = [p for p,h in FILES.items() if not (ROOT/p).is_file() or digest(ROOT/p)!=h]
if bad:
    raise SystemExit('Please restore the supplied runtime files: ' + ', '.join(bad))
print('All',len(FILES),'local assets verified.')

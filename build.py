import zipfile

with zipfile.ZipFile("warmshift.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("lambda_function.py", "solver.py", "index.html"):
        z.write(name)
print("wrote warmshift.zip")

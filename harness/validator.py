class Validator:
    def run_tests(self):
        result = subprocess.run(
            "pytest",
            shell=True,
            capture_output=True,
            text=True
        )

        success = result.returncode == 0
        output = result.stdout + result.stderr
        return success, output

    def validate_output(self, output: str):
        if not output.strip():
            return False, "empty output"

        if "traceback" in output.lower():
            return False, "runtime exception detected"

        return True, "validation passed"
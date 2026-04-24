import subprocess


class DockerSandbox:
    def execute(self, command: str):
        docker_cmd = f'''
        docker run --rm \
          -v $(pwd):/workspace \
          -w /workspace \
          python:3.11 \
          bash -c "{command}"
        '''

        result = subprocess.run(
            docker_cmd,
            shell=True,
            capture_output=True,
            text=True
        )

        return result.stdout or result.stderr
    
    
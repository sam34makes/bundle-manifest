# Contributing

Use Python 3.10 or newer in a virtual environment and run the CLI tests before
filing a pull request.

~~~sh
python -m pip install -e .
python -m unittest discover -s tests -v
~~~

For a bug report, include the command, the expected result, and a minimal
synthetic input that reproduces it. For a change, explain the use case and
cover the behavior with a CLI test.

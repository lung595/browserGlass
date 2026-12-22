"""tools/sign_companion.py sign sends nothing when extension/content.js is not
what src/ gives: AMO uses a version number up, even for the wrong add-on."""
import unittest
from unittest import mock

from test_sign_companion import EXT, SignCompanionCase, tool


class SignBuiltTest(SignCompanionCase):
    def sign(self, status):
        built = mock.Mock(main=mock.Mock(return_value=status))
        with mock.patch.object(tool, "load_module", return_value=built) as load:
            args = ["sign", "--ext", str(EXT), "--api-url", self.amo.api, "--state", self.state,
                    "--poll-interval", "0.01", "--timeout", "2"]
            with mock.patch.object(tool, "pack_bytes", side_effect=tool.ToolError("packed")):
                result = self.run_in(*args)
        self.assertIn("build.py", load.call_args_list[0][0][0])
        built.main.assert_called_once_with(["--check"])
        return result

    def test_a_stale_build_is_not_sent(self):
        code, line, err = self.sign(1)
        self.assertEqual((code, line["status"]), (1, "failed"))
        self.assertIn("not what src/ gives", err)
        self.assertNotIn("packed", err)
        self.assertEqual(self.amo.requests, [])

    def test_an_up_to_date_build_goes_on(self):
        code, _, err = self.sign(0)
        self.assertIn("packed", err)


if __name__ == "__main__":
    unittest.main()

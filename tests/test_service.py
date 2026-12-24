import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import load_test
from fastapi import HTTPException
from ml_service import main
from pydantic import ValidationError


class ServiceTests(unittest.TestCase):
    def test_examples_follow_contract(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        request = main.PredictRequest.model_validate_json((examples / "request.json").read_text())
        response = json.loads((examples / "response.json").read_text())
        self.assertEqual(request.features, load_test.DEFAULT_FEATURES)
        self.assertEqual(set(request.features), set(main.REQUIRED_FEATURES))
        model = Mock()
        model.predict.return_value = [response["prediction"]]
        with patch.object(main.app, "state", Mock(model=model)):
            self.assertEqual(main.predict(request).model_dump(), response)
            self.assertEqual(list(model.predict.call_args.args[0].columns), main.REQUIRED_FEATURES)

    def test_bad_keys_never_reach_model(self):
        model = Mock()
        for features in ({}, {"floor": 3}, dict(load_test.DEFAULT_FEATURES, unknown=0)):
            with patch.object(main.app, "state", Mock(model=model)):
                with self.assertRaises(HTTPException) as error:
                    main.predict(main.PredictRequest(user_id=1, features=features))
                self.assertEqual(error.exception.status_code, 422)
        model.predict.assert_not_called()

    def test_rejects_text_and_nonfinite_values(self):
        for value in ("invalid", "NaN", float("inf")):
            with self.assertRaises(ValidationError):
                main.PredictRequest(user_id=1, features={"floor": value})

    def test_warmup_is_not_in_latency_summary(self):
        argv = ["load_test", "--requests", "3", "--warmup", "2", "--delay", "0"]
        output = io.StringIO()
        with patch("sys.argv", argv), patch("load_test.requests.Session") as factory:
            session = factory.return_value.__enter__.return_value
            with redirect_stdout(output):
                load_test.main()
            self.assertEqual(session.post.call_count, 5)
            self.assertIn("success=3 failures=0", output.getvalue())

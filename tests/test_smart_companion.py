import unittest, threading, json
from unittest import mock
from nebula.core import smalltalk_reply,request_policy,search_results
from nebula.agent import Agent
from nebula.groq import retry_scope,request_with_retry,RateLimited,RequestCancelled
from test_tools import Resp, reply, MODELS, FINAL

class SmartCompanion(unittest.TestCase):
    def test_hi_is_local_even_with_tools_and_image(self):
        with mock.patch("nebula.agent.requests.get") as get, mock.patch("nebula.agent.requests.post") as post:
            plan,model,_=Agent().ask("k","Hi!",b"not an image",(),True,True,mock.Mock())
            self.assertEqual(model,"Local companion"); self.assertIn("Hi",plan.steps[0].text)
            get.assert_not_called(); post.assert_not_called()
        self.assertEqual(search_results("hi",[("Hi", "app")])[0].kind,"ask")
    def test_policy(self):
        self.assertEqual(request_policy("Hi"),(False,False,False))
        self.assertEqual(request_policy("What is calculus?"),(False,False,False))
        self.assertEqual(request_policy("Explain this error"),(True,False,True))
        self.assertEqual(request_policy("What is the latest Python version?"),(False,True,False))
        self.assertIsNone(request_policy("Is it good?")[0])
    def test_retry_exact_http_request(self):
        cancel=mock.Mock(); cancel.is_set.return_value=False; cancel.wait.return_value=False
        notify=mock.Mock(); fn=mock.Mock(side_effect=[Resp({},429,{"retry-after":"2"}),Resp({})])
        with retry_scope(cancel,notify):
            self.assertEqual(request_with_retry(fn,"same",json={"a":1}).status_code,200)
        self.assertEqual(fn.call_args_list,[mock.call("same",json={"a":1})]*2)
        self.assertEqual(notify.call_args_list,[mock.call(2.35,1),mock.call(0,1)])
    def test_cancel_during_wait(self):
        cancel=mock.Mock(); cancel.is_set.return_value=False; cancel.wait.return_value=True
        fn=mock.Mock(return_value=Resp({},429,{"retry-after":"60"}))
        with retry_scope(cancel,mock.Mock()), self.assertRaises(RequestCancelled): request_with_retry(fn)
        fn.assert_called_once()
    def test_retry_budget(self):
        cancel=mock.Mock(); cancel.is_set.return_value=False; cancel.wait.return_value=False
        fn=mock.Mock(return_value=Resp({},429,{"retry-after":"1"}))
        with retry_scope(cancel,mock.Mock(),attempts=2):
            self.assertEqual(request_with_retry(fn).status_code,429)
        self.assertEqual(fn.call_count,3)
    def test_resume_does_not_repeat_completed_tool(self):
        from nebula.tools import Toolbox
        from test_tools import call
        box=Toolbox("k",None,web=True,controls=False,learn=False)
        cancel=mock.Mock(); cancel.is_set.return_value=False; cancel.wait.return_value=False
        with retry_scope(cancel,mock.Mock()), mock.patch("nebula.agent.requests.get",return_value=MODELS), \
             mock.patch("nebula.agent.requests.post",side_effect=[reply(None,[call("web_search",{"query":"latest Python"})]),Resp({},429,{"retry-after":"1"}),reply(FINAL)]), \
             mock.patch.object(Toolbox,"web_search",return_value="result") as ws:
            Agent().ask("k","latest Python",None,(),False,False,box)
        ws.assert_called_once()

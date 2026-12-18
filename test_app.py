import os, tempfile, unittest
os.environ["DATABASE"] = tempfile.mktemp()
import app as neuriva
real_wiki, neuriva.chat.wiki = neuriva.chat.wiki, lambda text: None  # no network in tests

class Flows(unittest.TestCase):
    def post(self, c, page, **data):
        c.get("/")
        with c.session_transaction() as s: data["csrf"] = s["csrf"]
        return c.post("/" + page, data=data)

    def test_pages_and_privacy(self):
        a, b = neuriva.app.test_client(), neuriva.app.test_client()
        for p in neuriva.PAGES + ["admin"]: self.assertEqual(a.get("/" + p).status_code, 200)
        self.post(a, "settings", action="register", name="alice", password="password1")
        self.post(b, "settings", action="register", name="bobby", password="password2")
        self.assertIn(b"T1", self.post(a, "learn", action="plan", topic="Sleep", points="T1 | answer").data)
        self.assertIn(b"not contagious", self.post(a, "assistant", action="ask", text="wat is epilepsi?").data)
        self.post(a, "memory", action="add_card", front="SECRETCARD", back="x")
        for _ in range(2): self.post(a, "memory", action="remembered", id="1")
        self.assertIn(b"Estimated recall", a.get("/memory").data)
        self.post(b, "memory", action="delete_card", id="1")
        self.assertIn(b"SECRETCARD", a.get("/memory").data)
        self.assertNotIn(b"SECRETCARD", b.get("/memory").data)
        self.assertEqual(a.post("/memory", data={}).status_code, 400)
        self.assertEqual(self.post(a, "admin", action="delete_article", id="1").status_code, 403)

class Model(unittest.TestCase):
    def test_memory_model(self):
        m, w = neuriva.model, neuriva.model.START
        self.assertGreater(m.predict(w, 1, 1, 0), m.predict(w, 10, 1, 0))
        self.assertGreater(m.next_gap(w, 3, 0), m.next_gap(w, 1, 0))
        self.assertLess(m.predict(m.learn(w, 3, 1, 0, False), 3, 1, 0), m.predict(w, 3, 1, 0))

class Chat(unittest.TestCase):
    def test_understands_and_stays_safe(self):
        r = neuriva.chat.reply
        _, topic, source = r("what is a neuron")
        self.assertTrue(source.startswith("https://"))
        self.assertIn("synapse", r("show answer", topic)[0].lower())
        self.assertIn("Sleep", r("is sleeping good for my memory?")[0])
        self.assertIn("cannot diagnose", r("what medicine should I take")[0])
        self.assertIn("trusted adult", r("I want to die")[0])
        self.assertIn("not sure", r("price of a bicycle")[0])

class Splitting(unittest.TestCase):
    def test_splits_questions(self):
        answer = neuriva.chat.reply_all("What is a neuron? What is dopamine and why is sleep important?")[0]
        for word in ("nerve cell", "Dopamine", "Sleep helps"): self.assertIn(word, answer)
        self.assertIn("cannot diagnose", neuriva.chat.reply_all("What is memory? What medicine should I take?")[0])

class QuestionWords(unittest.TestCase):
    def test_question_words(self):
        r = neuriva.chat.reply_all
        self.assertIn("synapses", r("how do nerve cells communicate")[0])
        both = r("difference between dopamine and serotonin")[0]
        self.assertTrue("movement" in both and "mood" in both)
        self.assertIn("nerve cell", r("wat is a neuron")[0])
        self.assertIn("cannot diagnose", r("why do i need medicine")[0])

class Lab(unittest.TestCase):
    def test_results(self):
        c = neuriva.app.test_client()
        Flows.post(self, c, "settings", action="register", name="labuser", password="password3")
        with c.session_transaction() as s: token = s["csrf"]
        self.assertEqual(c.post("/lab/save", data={"csrf": token, "test": "span", "score": "6"}).status_code, 200)
        self.assertEqual(c.post("/lab/save", data={"csrf": token, "test": "span", "score": "99"}).status_code, 400)
        self.assertIn(b"Best: 6 digits", c.get("/lab").data)

if __name__ == "__main__":
    unittest.main()

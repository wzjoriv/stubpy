from devkit.notebooks.running import merge_streams


def test_consecutive_prints_of_one_stream_become_one_output():
    outputs = [{"output_type": "stream", "name": "stdout", "text": ["a\n"]},
               {"output_type": "stream", "name": "stdout", "text": "b\n"},
               {"output_type": "stream", "name": "stderr", "text": "warn\n"},
               {"output_type": "stream", "name": "stdout", "text": "c\n"}]
    assert merge_streams(outputs) == [{"output_type": "stream", "name": "stdout", "text": "a\nb\n"},
                                      {"output_type": "stream", "name": "stderr", "text": "warn\n"},
                                      {"output_type": "stream", "name": "stdout", "text": "c\n"}]


def test_rich_outputs_split_streams_and_stay_as_they_are():
    rich = {"output_type": "execute_result", "data": {"text/plain": "1"}, "metadata": {}, "execution_count": 1}
    outputs = [{"output_type": "stream", "name": "stdout", "text": "a\n"}, rich,
               {"output_type": "stream", "name": "stdout", "text": "b\n"}]
    assert merge_streams(outputs) == outputs

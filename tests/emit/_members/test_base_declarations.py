from stubpy.emit._members.base_declarations import declared_in_bases, source_annotations


def test_source_annotations_reads_only_emptied_classes():
    class Plain:
        x: int
    assert source_annotations(Plain) == frozenset()


def test_a_runtime_only_name_a_base_holds_is_declared():
    class Base:
        def encode(self) -> None: ...

    class Child(Base):
        pass
    assert declared_in_bases(Child, "encode", runtime_only=True)
    assert not declared_in_bases(Child, "missing", runtime_only=True)

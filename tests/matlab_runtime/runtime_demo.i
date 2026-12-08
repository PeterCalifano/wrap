#include <runtime_demo.h>

namespace demo
{
    enum Color
    {
        Red,
        Green,
        Blue
    };

    class Counter
    {
        Counter();
        Counter(int start);

        void increment();
        int count() const;
        double half() const;
        bool isPositive() const;

        string name() const;
        void setName(const string &n);

        Vector asVector() const;
        Matrix ramp(size_t rows, size_t cols) const;
        double sumVector(Vector v) const;
        double traceMatrix(Matrix m) const;
        double traceMatrixView(demo::ConstMatrixView m) const;
        double elem(Matrix m, int i, int j) const;

        Vector echoVector(Vector v) const;
        Matrix echoMatrix(Matrix m) const;
        Eigen::Matrix<uint8_t, Eigen::Dynamic, Eigen::Dynamic> echoBytes(
            const Eigen::Matrix<uint8_t, Eigen::Dynamic, Eigen::Dynamic>& values) const;
        Eigen::Matrix<float, Eigen::Dynamic, Eigen::Dynamic> echoSingles(
            const Eigen::Matrix<float, Eigen::Dynamic, Eigen::Dynamic>& values) const;
        Eigen::Matrix<uint64_t, Eigen::Dynamic, 1> echoOffsets(
            const Eigen::Matrix<uint64_t, Eigen::Dynamic, 1>& values) const;
        Eigen::Matrix<std::int16_t, 2, 3> echoFixed(
            const Eigen::Matrix<std::int16_t, 2, 3>& values) const;
        gtsam::Matrix23 echoMatrix23(const gtsam::Matrix23& values) const;
        gtsam::Vector3 echoVector3(const gtsam::Vector3& values) const;
        std::optional<double> echoOptional(const std::optional<double>& value) const;
        std::optional<demo::Counter> echoOptionalCounter(
            const std::optional<demo::Counter>& value) const;
        void noop() const;
        int echoInt(int x) const;
        bool echoBool(bool b) const;

        demo::Color favorite() const;
        int colorValue(demo::Color c) const;

        int addCount(demo::Counter @other) const;

        void mayThrow(bool doit) const;
    };

    virtual class Shape
    {
        double area() const;
    };

    virtual class Circle : demo::Shape
    {
        Circle();
        Circle(double r);
        double area() const;
        double radius() const;
    };

    demo::Shape *makeCircle(double r);
    demo::Shape *makeSquare(double side);
    std::shared_ptr<demo::Shape> echoShape(const std::shared_ptr<demo::Shape>& shape);

} // namespace demo

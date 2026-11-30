//===- MiniDialect.td - mini dialect ------------------------*- tablegen -*-===//
//
// 第 36 天创建的方言骨架：只登记"户口本"（名字 mini、C++ 命名空间 ::mini），
// 还没有任何算子——第 37 天在 MiniOps.td 里给它添第一个算子 mini.matmul。
//
// 第 49 天（第 7 周复盘）规范化：改用官方开关 hasConstantMaterializer = 1。
// materializeConstant 是基类 Dialect 的虚函数，MiniDialect.cpp 里的
// 类外定义需要类内有对应声明（C++ 规则：类外定义必须对应"本类里
// 声明的"成员）。Day 47 的做法是在 extraClassDeclaration 里手抄这条
// 声明（本环境实测可编译）；今天换成官方开关：Dialect 基类提供
// hasConstantMaterializer，置 1 后 mlir-tblgen 会在生成的 MiniDialect
// 类里声明
//   Operation *materializeConstant(OpBuilder&, Attribute, Type,
//                                  Location) override;
// 两种写法效果相同，官方开关省掉了手抄签名——基类签名变化时不用
// 跟着改（上游 arith 方言用的就是这个开关）。
//===----------------------------------------------------------------------===//

#ifndef MINI_DIALECT
#define MINI_DIALECT

include "mlir/IR/OpBase.td"

//===----------------------------------------------------------------------===//
// mini dialect 定义。
//===----------------------------------------------------------------------===//

def Mini_Dialect : Dialect {
    let name = "mini";
    let summary = "mini 编译器的张量算子方言";
    let description = [{
        mini 是本学习计划自定义的 MLIR 方言：先承载 MatMul、Add、Relu 等
        张量算子，再逐步长出 Shape 推导、融合与 Lowering 所需的能力。
    }];
    let cppNamespace = "::mini";

    // 第 49 天：声明"本方言提供常量物化钩子"。tblgen 由此在
    // MiniDialect 类里生成 materializeConstant 的声明（见文件头注释）。
    let hasConstantMaterializer = 1;
}

//===----------------------------------------------------------------------===//
// mini 算子的公共基类：姓 mini 的算子都从这里派生。
// Mnemonic 是不带姓的"名"（如 matmul），全名 = mini.matmul。
//===----------------------------------------------------------------------===//

class Mini_Op<string mnemonic, list<Trait> traits = []> :
        Op<Mini_Dialect, mnemonic, traits>;

#endif // MINI_DIALECT
